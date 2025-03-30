#include "Transfer.h"
#include "AnalysisTypes.h"
#include "debug.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/DebugInfo.h"
#include <llvm/IR/Instructions.h>
#include <z3++.h>

std::string getInstructionWithDebugInfo(llvm::Instruction *inst) {
  std::string info;
  llvm::raw_string_ostream rso(info);
  // 输出指令的 IR
  inst->print(rso);
  // 如果有调试信息，则附加文件名和行号
  if (auto dbgLoc = inst->getDebugLoc()) {
    rso << " // ";
    rso << dbgLoc->getFilename().str() << ":" << dbgLoc->getLine();
  }
  rso.flush();
  return info;
}

bool checkUnrecordedPtr(Value *ptr, State &state) {
  // 检查指针是否已经记录
  return state.pointsToMap[ptr].size() == 0;
}

inline z3::expr GetAllocaInstSize(AllocaInst *allocInst, State &state) {
  // 获取 AllocaInst 的大小
  auto sizeOpt = allocInst->getAllocationSizeInBits(DL);
  if (sizeOpt.has_value()) {
    return state.ctx->int_val(static_cast<int>(sizeOpt.value()) / 8);
  } else {
    WARN("Allocation size is unknown or dynamic");
    std::string varName = "alloc_" + std::to_string(uniqueCount++);
    return state.ctx->int_const(varName.c_str());
  }
}

void handleAlloca(AllocaInst *allocInst, State &state) {
  // Handle alloca instruction
  auto sizeExpr = GetAllocaInstSize(allocInst, state);
  PointsToEntry location{
      std::make_shared<MemoryLocation>(allocInst, sizeExpr, false),
      state.ctx->int_val(0)};
  state.allocatedLocations.insert(location.location);
  state.pointsToMap[allocInst].insert(location);
};

void handleStore(StoreInst *storeInst, State &state) {
  // Handle store instruction
  // *ptr = value
  Value *ptr = storeInst->getPointerOperand();
  Value *value = storeInst->getValueOperand();

  // 指针指向的地址
  auto &ptrObjects = state.pointsToMap[ptr];
  auto &valueObjects = state.pointsToMap[value];

  if (checkUnrecordedPtr(ptr, state)) {
    ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(storeInst));
  }
  for (auto &location : ptrObjects) {
    if (location.location->isFreed) {
      ERROR("Use After free detected : " +
            getInstructionWithDebugInfo(storeInst));
      return;
    }
    state.MemLocPointsTo[location.location] = valueObjects;
  }
};

void handleLoad(LoadInst *loadInst, State &state) {
  // Handle load instruction
  // value = *ptr
  Value *ptr = loadInst->getPointerOperand();
  Value *destVal = loadInst;

  // 原指针可能指向的集合
  auto &ptrObjects = state.pointsToMap[ptr];
  PointsToSet mergedSet; // 合并的内存位置集合

  if (checkUnrecordedPtr(ptr, state)) {
    ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(loadInst));
  }
  // 对于每个原指针指向的位点，如果他们也是指针，合并到mergedSet中
  for (auto &obj : ptrObjects) {
    if (obj.location->isFreed) {
      ERROR("UseAfter free detected : " +
            getInstructionWithDebugInfo(loadInst));
      return;
    }
    auto &valueObjects = state.MemLocPointsTo[obj.location];
    mergedSet.insert(valueObjects.begin(), valueObjects.end());
  }
  // 合并到destVal
  state.pointsToMap[destVal] = mergedSet;
}

void handleEqual(Value *lhs, Value *rhs, State &state) {
  // Handle equal instruction
  // lhs = rhs
  if (rhs->getType()->isPointerTy()) {
    // 如果是指针的赋值
    auto &rhsObjects = state.pointsToMap[rhs];
    state.pointsToMap[lhs] = rhsObjects;
  }
}

inline z3::expr GetMallocSize(CallInst *mallocInst, State &state) {
  // 获取 malloc 的大小
  auto *sizeValue = mallocInst->getArgOperand(0);
  if (auto *constInt = dyn_cast<ConstantInt>(sizeValue)) {
    return state.ctx->int_val(constInt->getZExtValue());
  } else {
    WARN("Malloc size is unknown or dynamic");
    std::string varName = "malloc_" + std::to_string(uniqueCount++);
    return state.ctx->int_const(varName.c_str());
  }
}

void handleMalloc(CallInst *mallocInst, State &state) {
  // Handle malloc instruction
  auto sizeExpr = GetMallocSize(mallocInst, state);

  // 打印出sizeExpr
  // LOG("Malloc sizeExpr: " + sizeExpr.to_string());

  PointsToEntry location{
      std::make_shared<MemoryLocation>(mallocInst, sizeExpr, true),
      state.ctx->int_val(0)};

  state.allocatedLocations.insert(location.location);
  state.pointsToMap[mallocInst].insert(location);
}

void handleFree(CallInst *freeInst, State &state) {
  // Handle free instruction
  auto ptr = freeInst->getArgOperand(0);
  auto &ptrObjects = state.pointsToMap[ptr];

  if (checkUnrecordedPtr(ptr, state)) {
    ERROR("Ptr Not Found in : " + getInstructionWithDebugInfo(freeInst));
  }
  for (auto &location : ptrObjects) {
    if (location.location->isFreed) {
      ERROR("Double free detected : " + getInstructionWithDebugInfo(freeInst));
      return;
    }
    location.location->isFreed = true;
    state.freedLocations.insert(location.location);
  }
}

void handleCall(CallInst *callInst, State &state) {
  // Handle call instruction
  Function *callee = callInst->getCalledFunction();
  if (callee == nullptr) {
    // 间接调用
    WARN("Indirect call detected : " + getInstructionWithDebugInfo(callInst));
    return;
  } else { // 直接调用
    if (callee->getName() == "malloc") {
      handleMalloc(callInst, state);
    } else if (callee->getName() == "free") {
      handleFree(callInst, state);
    }
  }
}

State transfer(Instruction &I, const State &input) {
  State output = input;
  if (auto *allocInst = dyn_cast<AllocaInst>(&I)) {
    handleAlloca(allocInst, output);
  } else if (auto *storeInst = dyn_cast<StoreInst>(&I)) {
    handleStore(storeInst, output);
  } else if (auto *loadInst = dyn_cast<LoadInst>(&I)) {
    handleLoad(loadInst, output);
  } else if (auto *callInst = dyn_cast<CallInst>(&I)) {
    handleCall(callInst, output);
  } else if (auto *binaryInst = dyn_cast<BinaryOperator>(&I)) {
    Value *lhs = binaryInst->getOperand(0);
    Value *rhs = binaryInst->getOperand(1);
    handleEqual(lhs, rhs, output);
  }
  return output;
}
