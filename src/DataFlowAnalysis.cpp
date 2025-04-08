#include "DataFlowAnalysis.h"
#include "AnalysisTypes.h"
#include "Transfer.h"
#include "debug.h"
#include "llvm/IR/CFG.h"
#include <llvm/IR/BasicBlock.h>
#include <map>
#include <memory>
#include <queue>
#include <set>

using namespace llvm;

void mergeState(State &dst, const State &src) {
  for (const auto &entry : src.pointsToMap) {
    auto &dstSet = dst.pointsToMap[entry.first];
    dstSet.insert(entry.second.begin(), entry.second.end());
  }
  for (const auto &entry : src.MemLocPointsTo) {
    auto &dstSet = dst.MemLocPointsTo[entry.first];
    dstSet.insert(entry.second.begin(), entry.second.end());
  }
  dst.freedLocations.insert(src.freedLocations.begin(),
                            src.freedLocations.end());
  dst.allocatedLocations.insert(src.allocatedLocations.begin(),
                                src.allocatedLocations.end());
  dst.symbolManager.merge(src.symbolManager);
}

void mergePredecessors(
    std::shared_ptr<State> state,
    const std::map<BasicBlock *, std::shared_ptr<State>> &blockStates,
    BasicBlock *BB) {
  for (BasicBlock *pred : predecessors(BB)) {
    auto it = blockStates.find(pred);
    if (it != blockStates.end()) {
      mergeState(*state, *(it->second));
    }
  }
}

void runDataFlowAnalysis(Function &F) {
  LOG("Running data flow analysis on function: " + std::string(F.getName()));
  auto *entryBlock = &F.getEntryBlock();
  std::shared_ptr<z3::context> ctx = std::make_shared<z3::context>();

  std::queue<BasicBlock *> worklist;
  std::set<BasicBlock *> workListSet;
  std::set<BasicBlock *> visited;
  std::map<BasicBlock *, std::shared_ptr<State>> blockStates;

  blockStates[entryBlock] = std::make_shared<State>(ctx);
  worklist.push(entryBlock);

  while (!worklist.empty()) {
    BasicBlock *BB = worklist.front();
    worklist.pop();

    // 初始化当前状态并合并前驱状态
    auto currentState = std::make_shared<State>(ctx);
    mergePredecessors(currentState, blockStates, BB);

    for (Instruction &I : *BB) {
      transfer(I, currentState);
    }
    visited.insert(BB);

    auto oldState = blockStates[BB];

    if (oldState == nullptr ||
        *currentState != *oldState) { // Check if the state has changed
      blockStates[BB] = currentState;
      for (BasicBlock *succ : successors(BB)) {
        if (visited.find(succ) == visited.end() &&
            workListSet.find(succ) == workListSet.end()) {
          workListSet.insert(succ);
          worklist.push(succ);
        }
      }
    }
  }
}
