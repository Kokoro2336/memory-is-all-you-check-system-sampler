#include "Transfer.h"
#include "AnalysisTypes.h"
#include "Checks.h"
#include "Log.h"
#include "SymbolManager.h"
#include "debug.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/DerivedTypes.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"
#include <cstdint>
#include <llvm/IR/InstrTypes.h>
#include <llvm/IR/Value.h>
#include <z3++.h>

void handleAlloca(AllocaInst *allocInst, State &state) {
  // Handle alloca instruction
  auto sizeExpr = state.symbolManager.GetAllocaInstSize(allocInst);
  PointsToEntry location{
      std::make_shared<MemoryLocation>(allocInst, sizeExpr, false),
      state.symbolManager.GetStaticNum(0)};
  state.allocatedLocations.insert(location.location);
  state.pointsToMap[allocInst].insert(location);
};

void handleStore(StoreInst *storeInst, State &state) {
  // Handle store instruction
  // *ptr = value
  Value *ptr = storeInst->getPointerOperand();
  Value *value = storeInst->getValueOperand();
  exprSet exprset = state.symbolManager.valueToZ3Expr(value);

  // 指针指向的地址
  auto &ptrObjects = state.pointsToMap[ptr];
  auto &valueObjects = state.pointsToMap[value];

  checkUsePtr(ptr, state, storeInst);

  for (auto &location : ptrObjects) {
    // 如果value的符号在符号记录器中记录了，传递给ptr对应的内存地址
    state.symbolManager.set({location.location->allocSite, location.offset},
                            exprset);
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
    // 处理符号关系的合并
    // 把ptr指向的内存位置的符号表达式合并到destVal的符号表达式中
    state.symbolManager.add(destVal,
                            state.symbolManager.valueToZ3Expr(
                                {obj.location->allocSite, obj.offset}));
    MemoryLocationKey key{obj.location, obj.offset};
    auto &valueObjects = state.MemLocPointsTo[key];
    mergedSet.insert(valueObjects.begin(), valueObjects.end());
  }
  // 合并到destVal
  state.pointsToMap[destVal] = mergedSet;
}

void handleMalloc(CallInst *mallocInst, State &state) {
  // Handle malloc instruction
  auto sizeExpr =
      state.symbolManager.valueToZ3Expr(mallocInst->getArgOperand(0));

  PointsToEntry location{
      std::make_shared<MemoryLocation>(mallocInst, *sizeExpr.begin(), true),
      state.symbolManager.GetStaticNum(0)};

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
  z3::expr offsetExpr = state.symbolManager.GetStaticNum(0);
  Type *currtentType = baseType;
  // 如果只有一个 index，通常是简单的指针算术
  if (GEP->getNumIndices() == 1) {
    // 获取该 index 并转换为符号表达式
    Value *index = GEP->getOperand(1);
    z3::expr indexExpr = *state.symbolManager.valueToZ3Expr(index).begin();
    uint64_t typeSize = DL.getTypeAllocSize(baseType);
    z3::expr stepSize = state.symbolManager.GetStaticNum(typeSize);
    offsetExpr = indexExpr * stepSize;
  } else {
    for (unsigned i = 1; i < GEP->getNumIndices(); i++) {
      auto index = GEP->getOperand(i + 1);
      auto indexExpr = *state.symbolManager.valueToZ3Expr(index).begin();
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

      z3::expr stepSIze = state.symbolManager.GetStaticNum(typeSize);
      offsetExpr = offsetExpr + indexExpr * stepSIze;
      currtentType = GetElementPtrInst::getTypeAtIndex(currtentType, index);
    }
  }
  return offsetExpr.simplify();
}

void handleGEP(GetElementPtrInst *GEP, State &state) {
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
  } else if (auto *gepInst = dyn_cast<GetElementPtrInst>(&I)) {
    handleGEP(gepInst, output);
  }
  return output;
}
