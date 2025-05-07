#pragma once

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <map>
#include <queue>
#include "ProgramState.h"
class WorkItem {
   public:
    // 处理的基本块
    llvm::BasicBlock* BB;

    ProgramState::ProgramStatePtr state;
    int loopHeaderVisitCount = 0;

    WorkItem(llvm::BasicBlock* bb, const ProgramState::ProgramStatePtr& state,
             int loopHeaderVisitCount = 0)
        : BB(bb), state(state), loopHeaderVisitCount(loopHeaderVisitCount) {}
};

class WorkList {
   public:
    std::map<llvm::BasicBlock*,
             std::unordered_set<ProgramState::ProgramStatePtr>>
        stateCache;
    explicit WorkList(llvm::Function* F) : F_(F), DT_(*F) { Li_.analyze(DT_); }

    void run();

   private:
    std::queue<WorkItem> workList_;
    llvm::Function* F_;
    llvm::LoopInfo Li_;
    llvm::DominatorTree DT_;

    // 添加辅助方法检查是否超过循环限制
    static bool exceedsLoopLimit(WorkItem& item);
    void processWorkItem(WorkItem& item);
    void processLoopHeader(WorkItem& item);

    void handleBranch(llvm::BranchInst* br, WorkItem& item);
};
