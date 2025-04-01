#include "Transfer.h"
#include "AnalysisTypes.h"
#include "Checks.h"
#include "Log.h"
#include "debug.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/DerivedTypes.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"
#include <cstdint>
#include <llvm/IR/Value.h>
#include <z3++.h>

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

  checkUsePtr(ptr, state, storeInst);

  for (auto &location : ptrObjects) {
    MemoryLocationKey key{location.location, location.offset};
    state.MemLocPointsTo[key] = valueObjects;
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

  checkUsePtr(ptr, state, loadInst);

  // 对于每个原指针指向的位点，如果他们也是指针，合并到mergedSet中
  for (auto &obj : ptrObjects) {
    MemoryLocationKey key{obj.location, obj.offset};
    auto &valueObjects = state.MemLocPointsTo[key];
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

z3::expr valueToZ3Expr(Value *v, State &state) {
  auto ctx = state.ctx;
  if (ConstantInt *CI = dyn_cast<ConstantInt>(v)) {
    // LOG("ConstantInt size : " + std::to_string(CI->getSExtValue()));
    return ctx->int_val(CI->getSExtValue());
  } else {
    auto it = state.valueToExprMap.find(v);
    if (it == state.valueToExprMap.end()) {
      std::string varName =
          v->getName().str() + "_" + std::to_string(uniqueCount++);
      z3::expr expr = ctx->int_const(varName.c_str()).simplify();
      state.valueToExprMap.insert({v, expr});
      // LOG("Create new expr: " + expr.to_string() + " for " +
      //     v->getName().str());
      return expr;
    } else {
      // LOG("Reuse expr: " + it->second.to_string() + " for " +
      //     v->getName().str());
      return it->second;
    }
  }
}

void handleMalloc(CallInst *mallocInst, State &state) {
  // Handle malloc instruction
  auto sizeExpr = valueToZ3Expr(mallocInst->getArgOperand(0), state);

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
    // 指针不能有偏移量
    if (location.offset.get_numeral_int() != 0) {
      ERROR("Free with offset detected : " +
            getInstructionWithDebugInfo(freeInst));
      return;
    }
    // 检查是否已经释放
    if (location.location->isFreed) {
      ERROR("Double free detected : " + getInstructionWithDebugInfo(freeInst));
      return;
    }
    location.location->isFreed = true;
    state.freedLocations.insert(location.location);
  }
}

z3::expr GetGEPOffsetExpr(GetElementPtrInst *GEP, State &state) {
  Type *baseType = GEP->getSourceElementType();
  z3::expr offsetExpr = state.ctx->int_val(0);
  Type *currtentType = baseType;
  // 如果只有一个 index，通常是简单的指针算术
  if (GEP->getNumIndices() == 1) {
    // 获取该 index 并转换为符号表达式
    Value *index = GEP->getOperand(1);
    z3::expr indexExpr = valueToZ3Expr(index, state);
    uint64_t typeSize = DL.getTypeAllocSize(baseType);
    z3::expr stepSize = state.ctx->int_val(typeSize);
    offsetExpr = indexExpr * stepSize;
  } else {
    for (unsigned i = 1; i < GEP->getNumIndices(); i++) {
      auto index = GEP->getOperand(i + 1);
      auto indexExpr = valueToZ3Expr(index, state);
      uint64_t typeSize = 0;
      if (auto *ST = dyn_cast<StructType>(currtentType)) {
        ConstantInt *indexCI = dyn_cast<ConstantInt>(index);
        ASSERT(indexCI, "Index is not a constant int");
        unsigned field = indexCI->getZExtValue();
        typeSize = DL.getStructLayout(ST)->getElementOffset(field);
      } else {
        Type *elemType = GetElementPtrInst::getTypeAtIndex(currtentType, index);
        typeSize = DL.getTypeAllocSize(elemType);
      }

      z3::expr stepSIze = state.ctx->int_val(typeSize);
      offsetExpr = offsetExpr + indexExpr * stepSIze;
      currtentType = GetElementPtrInst::getTypeAtIndex(currtentType, index);
    }
  }
  return offsetExpr.simplify();
}

void handleGEP(GetElementPtrInst *GEP, State &state) {
  auto ctx = state.ctx;
  Value *basePtr = GEP->getPointerOperand();
  PointsToSet &baseEntries = state.pointsToMap[basePtr];
  PointsToSet gepEntries;
  z3::expr offset = GetGEPOffsetExpr(GEP, state);
  for (auto &entry : baseEntries) {
    gepEntries.insert({entry.location, (entry.offset + offset).simplify()});
  }
  state.pointsToMap[GEP] = gepEntries;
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
  } else if (auto *gepInst = dyn_cast<GetElementPtrInst>(&I)) {
    handleGEP(gepInst, output);
  }
  return output;
}
