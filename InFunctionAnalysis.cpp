#include "llvm/ADT/DenseMap.h"
#include "llvm/IR/Analysis.h"
#include "llvm/IR/CFG.h"
#include "llvm/IR/Constants.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/Module.h"

#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/Value.h>
#include <llvm/IRReader/IRReader.h>
#include <llvm/Support/Casting.h>
#include <llvm/Support/SourceMgr.h>
#include <map>
#include <memory>
#include <queue>
#include <set>
#include <string>

#include "debug.h"

using namespace llvm;
// using namespace std;

DataLayout DL;

struct MemoryLocation {
  Instruction *allocSite;
  int size;
  bool isFreed;
};

using PointsToSet = std::set<MemoryLocation *>;
using VarPointsToMap = DenseMap<Value *, PointsToSet>;

struct State {
  // 变量 -> 内存集合
  VarPointsToMap pointsToMap;
  // 内存位置 -> 内存集合
  std::map<MemoryLocation *, PointsToSet> MemLocPointsTo;
  std::set<MemoryLocation *> freedLocations;
  std::set<MemoryLocation *> allocatedLocations;

  bool operator==(const State &other) const {
    return pointsToMap == other.pointsToMap &&
           MemLocPointsTo == other.MemLocPointsTo &&
           freedLocations == other.freedLocations &&
           allocatedLocations == other.allocatedLocations;
  }
  bool operator!=(const State &other) const { return !(*this == other); }
};

void handleAlloca(AllocaInst *allocInst, State &state) {
  // Handle alloca instruction
  auto sizeOpt = allocInst->getAllocationSizeInBits(DL);
  int size = 0;
  if (sizeOpt.has_value()) {
    size = static_cast<int>(sizeOpt.value()) / 8;
  } else {
    WARN("Allocation size is unknown or dynamic");
  }
  auto *location = new MemoryLocation{allocInst, size, false};
  state.allocatedLocations.insert(location);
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

  int size = ptrObjects.size();

  if (size == 0) {
    ERROR("Store instruction: " + std::string(storeInst->getOpcodeName()) +
          " ptr not found in pointsToMap");
    return;
  } else if (size == 1) {
    // 只有一个指针 如果发现ptr指向的内存已经释放，可以直接报ERROR
    auto *location = *ptrObjects.begin();
    if (location->isFreed) {
      ERROR("Store instruction: " + std::string(storeInst->getOpcodeName()) +
            " ptr has been freed");
      return;
    }
    // 流不敏感
    state.MemLocPointsTo[location] = valueObjects;
  } else {
    // 有多个指针，出现内存问题只能报WARN
    for (auto *location : ptrObjects) {
      if (location->isFreed) {
        WARN("Store instruction: " + std::string(storeInst->getOpcodeName()) +
             " ptr may have been freed");
        return;
      }
      state.MemLocPointsTo[location] = valueObjects;
    }
  }
};

void handleLoad(LoadInst *loadInst, State &state) {
  // Handle load instruction
  // value = *ptr
  Value *ptr = loadInst->getPointerOperand();
  Value *destVal = loadInst;

  // 原指针可能指向的集合
  auto &ptrObjects = state.pointsToMap[ptr];
  int size = ptrObjects.size();
  PointsToSet mergedSet; // 合并的内存位置集合

  if (size == 0) {
    // 没有找到原指针指向的内存信息
    ERROR("Load instruction: " + std::string(loadInst->getOpcodeName()) +
          " ptr not found in pointsToMap");
    return;
  }

  // 对于每个原指针指向的位点，如果他们也是指针，合并到mergedSet中
  for (auto *obj : ptrObjects) {
    if (obj->isFreed) {
      WARN("Load instruction: " + std::string(loadInst->getOpcodeName()) +
           " ptr may have been freed");
      return;
    }
    auto &valueObjects = state.MemLocPointsTo[obj];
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
    // 向lhs可能指向的内存位置添加rhs可能指向的内存位置
    // for (auto *obj : rhsObjects) {
    //   state.pointsToMap[lhs].insert(obj);
    // }
    state.pointsToMap[lhs] = rhsObjects;
  }
}

void handleMalloc(CallInst *mallocInst, State &state) {
  // Handle malloc instruction
  auto sizeValue = mallocInst->getArgOperand(0);
  int allocatedBytes = 0;
  if (auto *constInt = dyn_cast<ConstantInt>(sizeValue)) {
    allocatedBytes = constInt->getZExtValue();
  } else {
    WARN("Malloc instruction: " + std::string(mallocInst->getOpcodeName()) +
         " size not a constant");
    allocatedBytes = -1; // 代表不能在编译期间确定大小
  }
  auto *location = new MemoryLocation{mallocInst, allocatedBytes, false};
  state.allocatedLocations.insert(location);
  state.pointsToMap[mallocInst].insert(location);
}

void handleFree(CallInst *freeInst, State &state) {
  // Handle free instruction
  auto ptr = freeInst->getArgOperand(0);
  auto &ptrObjects = state.pointsToMap[ptr];

  int size = ptrObjects.size();
  if (size == 0) {
    ERROR("Free instruction: " + std::string(freeInst->getOpcodeName()) +
          " ptr not found in pointsToMap");
    return;
  } else if (size == 1) {
    // 只有一个指针
    auto *location = *ptrObjects.begin();
    if (location->isFreed) {
      ERROR("Double free detected: " + std::string(freeInst->getOpcodeName()));
      return;
    }
    location->isFreed = true;
    state.freedLocations.insert(location);
  } else {
    // 有多个指针，出现内存问题只能报WARN
    for (auto *location : ptrObjects) {
      if (location->isFreed) {
        WARN("Double free detected" + std::string(freeInst->getOpcodeName()) +
             " ptr may have been freed");
        return;
      }
    }
  }
}

void handleCall(CallInst *callInst, State &state) {
  // Handle call instruction
  Function *callee = callInst->getCalledFunction();
  if (callee == nullptr) {
    // 间接调用
    WARN("Indirect call instruction: " +
         std::string(callInst->getOpcodeName()));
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
  }
  return output;
}

void mergeState(State &dst, State &src) {
  for (const auto &entry : src.pointsToMap) {
    auto &dstSet = dst.pointsToMap[entry.first];
    const auto &srcSet = entry.second;
    dstSet.insert(srcSet.begin(), srcSet.end());
  }
  for (const auto &entry : src.MemLocPointsTo) {
    auto &dstSet = dst.MemLocPointsTo[entry.first];
    const auto &srcSet = entry.second;
    dstSet.insert(srcSet.begin(), srcSet.end());
  }
  for (const auto &entry : src.freedLocations) {
    dst.freedLocations.insert(entry);
  }
  for (const auto &entry : src.allocatedLocations) {
    dst.allocatedLocations.insert(entry);
  }
}

State mergePredecessors(State &state,
                        std::map<BasicBlock *, State> &blockStates,
                        BasicBlock *BB) {
  State mergedState = state;
  for (BasicBlock *pred : predecessors(BB)) {
    auto it = blockStates.find(pred);
    if (it != blockStates.end()) {
      mergeState(mergedState, it->second);
    }
  }
  return mergedState;
}

void runDataFlowAnalysis(Function &F) {
  LOG("Running data flow analysis on function: " + std::string(F.getName()));

  State initialState;
  State currentState = initialState;

  std::queue<BasicBlock *> worklist;
  std::map<BasicBlock *, State> blockStates;

  worklist.push(&F.getEntryBlock());

  while (!worklist.empty()) {
    BasicBlock *BB = worklist.front();
    worklist.pop();

    // 合并前驱块状态
    currentState = mergePredecessors(currentState, blockStates, BB);

    State oldState = blockStates[BB];
    for (Instruction &I : *BB) {
      currentState = transfer(I, currentState);
    }

    // 如果状态更新了，更新并且添加后继块到工作列表
    if (currentState != oldState) {
      blockStates[BB] = currentState;

      for (BasicBlock *succ : successors(BB)) {
        worklist.push(succ);
      }
    }
  }
}

std::string Tests[] = {
    "DoubleFree.ll",
};

int main() {
  // 读取test.ll并进行分析
  LLVMContext context;
  SMDiagnostic err;
  for (const auto &test : Tests) {
    auto module = parseIRFile(test, err, context);
    if (!module) {
      err.print("Error reading IR file", llvm::errs());
      return 1;
    }
    for (Function &F : *module) {
      if (F.isDeclaration())
        continue;
      runDataFlowAnalysis(F);
    }
  }
}