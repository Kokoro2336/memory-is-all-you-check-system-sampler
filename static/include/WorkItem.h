#pragma once

#include <llvm/IR/BasicBlock.h>
#include "ProgramState.h"
#include "WorkItemState.h"
#include "config.h"

struct WorkItem {
    // 处理的基本块
    ProgramState::ProgramStatePtr state = nullptr;
    CallStack_t callStack;
    WorkItemState workState;

    WorkItem() = default;

    template <typename... Args>
    WorkItem(const ProgramState::ProgramStatePtr& s, const CallStack_t& cs,
             Args&&... args)
        : state(s), callStack(cs), workState(std::forward<Args>(args)...) {}
    template <typename... Args>
    WorkItem(ProgramState::ProgramStatePtr&& s, CallStack_t&& cs,
             Args&&... args)
        : state(std::move(s)),
          callStack(std::move(cs)),
          workState(std::forward<Args>(args)...) {}

    bool exceedsLoopLimit() {
        if (++getLoopHeaderVisitCount() >
            CONFIG.program_config.max_loop_times) {
            getLoopHeaderVisitCount() = 0;
            return true;
        }
        return false;
    }

    auto& getCallStack() const { return callStack; }
    ProgramState::ProgramStatePtr& getState() { return state; }
    llvm::BasicBlock* getBB() const { return workState.BB; }
    llvm::BasicBlock::iterator& getNextIt() { return workState.nextIt; }
    llvm::Function* getCurrFunc() const { return workState.currFunc; }
    int& getLoopHeaderVisitCount() { return workState.loopHeaderVisitCount; }
};