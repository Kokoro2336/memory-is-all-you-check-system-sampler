#pragma once

#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Function.h>
#include <map>
#include <queue>
#include "ProgramState.h"
class WorkItem {
   public:
    // 处理的基本块
    llvm::BasicBlock* BB;
    //
    std::vector<ProgramState::ProgramStatePtr> states;
};

class WorkList {
   public:
    llvm::Function* F;
    std::queue<WorkItem> workList;
    std::map<llvm::BasicBlock*,
             std::unordered_set<ProgramState::ProgramStatePtr>>
        stateCache;
    explicit WorkList(llvm::Function* F) : F(F) {}
    void run();
};
