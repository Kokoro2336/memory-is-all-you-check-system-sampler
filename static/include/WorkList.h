#pragma once

#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Function.h>
#include <map>
#include <memory>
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
    explicit WorkList(llvm::Function* F) : F_(F) {}
    void addState(llvm::BasicBlock*, ProgramState::ProgramStatePtr);
    void processWorkItem(WorkItem& item);
    void run();

   private:
    std::queue<WorkItem> workList_;
    llvm::Function* F_;

    void handleBranch(llvm::BranchInst* br, WorkItem& item);
};
