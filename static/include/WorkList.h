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

    // 添加循环计数器，记录每个循环头部的访问次数
    std::map<llvm::BasicBlock*, unsigned> loopHeaderVisitCount_;
    // 添加辅助方法检查是否超过循环限制
    bool exceedsLoopLimit(llvm::BasicBlock* BB);
    void addState(llvm::BasicBlock*, ProgramState::ProgramStatePtr);
    void processWorkItem(WorkItem& item);
    void processLoopHeader(WorkItem& item);

    void handleBranch(llvm::BranchInst* br, WorkItem& item);
};
