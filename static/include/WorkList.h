#pragma once

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <map>
#include <queue>
#include "ProgramState.h"

// 工作项本身的一些状态，在函数返回时需要恢复
struct WorkItemState {
    llvm::BasicBlock* BB;
    llvm::BasicBlock::iterator nextIt;
    int loopHeaderVisitCount = 0;

    WorkItemState(llvm::BasicBlock* bb, llvm::BasicBlock::iterator it,
                  int cnt = 0)
        : BB(bb), nextIt(it), loopHeaderVisitCount(cnt) {}
    explicit WorkItemState(llvm::BasicBlock* bb, int cnt = 0)
        : BB(bb), nextIt(bb->begin()), loopHeaderVisitCount(cnt) {}
    WorkItemState() {
        BB = nullptr;
        loopHeaderVisitCount = 0;
    }
};
struct CallFrame {
    WorkItemState callState;
    llvm::Instruction* callInst;
};

class WorkItem {
   public:
    // 处理的基本块
    WorkItemState workState;
    ProgramState::ProgramStatePtr state;
    std::vector<CallFrame> callStack;

    WorkItem(llvm::BasicBlock* bb, const ProgramState::ProgramStatePtr& st,
             llvm::BasicBlock::iterator it, int cnt = 0,
             std::vector<CallFrame> cs = {})
        : workState(bb, it, cnt), state(st), callStack(std::move(cs)) {}
    WorkItem(llvm::BasicBlock* bb, const ProgramState::ProgramStatePtr& st,
             int cnt = 0, std::vector<CallFrame> cs = {})
        : workState(bb, cnt), state(st), callStack(std::move(cs)) {}
    WorkItem(WorkItemState st, const ProgramState::ProgramStatePtr& st2,
             std::vector<CallFrame> cs = {})
        : workState(st), state(st2), callStack(std::move(cs)) {}

    llvm::BasicBlock* getBB() const { return workState.BB; }
    llvm::BasicBlock::iterator& getNextIt() { return workState.nextIt; }
    int& getLoopHeaderVisitCount() { return workState.loopHeaderVisitCount; }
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

    bool handleCall(llvm::CallInst* call, WorkItem& item);
    void handleReturn(llvm::ReturnInst* ret, WorkItem& item);
    void handleBranch(llvm::BranchInst* br, WorkItem& item);
};
