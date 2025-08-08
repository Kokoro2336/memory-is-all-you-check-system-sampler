#pragma once

#include <llvm/IR/BasicBlock.h>
#include "ProgramState.h"
#include "config.h"

struct WorkItemState {
    llvm::BasicBlock* BB;
    llvm::BasicBlock::iterator nextIt;
    llvm::Function* currFunc = nullptr;
    int loopHeaderVisitCount = 0;

    WorkItemState(llvm::BasicBlock* bb, llvm::BasicBlock::iterator it,
                  llvm::Function* currFunc, int cnt = 0)
        : BB(bb), nextIt(it), currFunc(currFunc), loopHeaderVisitCount(cnt) {}
    explicit WorkItemState(llvm::BasicBlock* bb, llvm::Function* currFunc,
                           int cnt = 0)
        : BB(bb),
          nextIt(bb->begin()),
          currFunc(currFunc),
          loopHeaderVisitCount(cnt) {}
    WorkItemState() {
        BB = nullptr;
        currFunc = nullptr;
        loopHeaderVisitCount = 0;
    }
};

struct CallFrame {
    WorkItemState callState;
    llvm::CallInst* callInst;
};

struct WorkItem {
    // 处理的基本块
    using CallStack_t = std::vector<CallFrame>;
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