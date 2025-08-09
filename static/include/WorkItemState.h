#pragma once

#include <llvm/IR/BasicBlock.h>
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

    bool operator<(const WorkItemState& other) const {
        if (BB != other.BB) {
            return BB < other.BB;
        }
        if (currFunc != other.currFunc) {
            return currFunc < other.currFunc;
        }
        if (&*nextIt != &*other.nextIt) {
            return &*nextIt < &*other.nextIt;
        }
        return loopHeaderVisitCount < other.loopHeaderVisitCount;
    }
};

struct CallFrame {
    WorkItemState callState;
    llvm::CallInst* callInst;
    std::string functionName;

    bool operator<(const CallFrame& other) const {
        if (callInst != other.callInst) {
            return callInst < other.callInst;
        }
        return callState < other.callState;
    }
};
using CallStack_t = std::vector<CallFrame>;