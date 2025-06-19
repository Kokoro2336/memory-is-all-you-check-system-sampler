#pragma once

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/Module.h>
#include <map>
#include <memory>
#include <queue>
#include <utility>
#include <vector>
#include "ProgramState.h"

// 工作项本身的一些状态，在函数返回时需要恢复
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

class WorkItem {
   public:
    // 处理的基本块
    using CallStack_t = std::vector<CallFrame>;
    ProgramState::ProgramStatePtr state;
    CallStack_t callStack;
    WorkItemState workState;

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

    llvm::BasicBlock* getBB() const { return workState.BB; }
    llvm::BasicBlock::iterator& getNextIt() { return workState.nextIt; }
    llvm::Function* getCurrFunc() const { return workState.currFunc; }
    int& getLoopHeaderVisitCount() { return workState.loopHeaderVisitCount; }
};

class WorkList {
   public:
    std::map<llvm::BasicBlock*,
             std::unordered_set<ProgramState::ProgramStatePtr>>
        stateCache;
    explicit WorkList(std::unique_ptr<llvm::Module>& M) : M_(std::move(M)) {
        initializeGlobals();
    };

    std::unique_ptr<llvm::Module> run(const std::string& start_name = "main");

   private:
    std::queue<WorkItem> workList_;
    ProgramState::ProgramStatePtr globalInitState_;

    // 初始化全局变量
    void initializeGlobals() {
        // 为第一个工作项创建一个初始状态
        auto initial_state =
            std::make_shared<ProgramState>(M_->getDataLayout());
        // 初始化所有全局变量
        initial_state->initializeGlobals(M_.get());

        // 保存初始状态，所有函数分析都从这个状态开始
        globalInitState_ = initial_state;
    }

    std::unique_ptr<llvm::Module> M_;
    std::map<llvm::Function*, llvm::LoopInfo> loopInfoCache_;
    std::map<llvm::Function*, llvm::DominatorTree> dominatorTreeCache_;
    // 添加辅助方法检查是否超过循环限制
    static bool exceedsLoopLimit(WorkItem& item);
    void processWorkItem(WorkItem& item);
    void processLoopHeader(WorkItem& item, llvm::Loop* l);

    // 一些会影响工作队列的指令
    bool handleCall(llvm::CallInst* call, WorkItem& item);
    void handleReturn(llvm::ReturnInst* ret, WorkItem& item);
    void handleBranch(llvm::BranchInst* br, WorkItem& item);
    void handleSwitch(llvm::SwitchInst* sw, WorkItem& item);

    llvm::LoopInfo& getLoopInfo(llvm::Function* F) {
        auto it = loopInfoCache_.find(F);
        if (it != loopInfoCache_.end()) {
            return it->second;
        }
        auto& dt = getDominatorTree(F);
        auto& li = loopInfoCache_[F];
        li.analyze(dt);
        return li;
    }
    llvm::DominatorTree& getDominatorTree(llvm::Function* F) {
        auto it = dominatorTreeCache_.find(F);
        if (it != dominatorTreeCache_.end()) {
            return it->second;
        }
        auto& dt = dominatorTreeCache_[F];
        dt.recalculate(*F);
        return dt;
    }
    int getVisitCountWhenLeavingBasicBlock(WorkItem& item,
                                           llvm::BasicBlock* exit_bb) {
        llvm::Loop* current_loop =
            getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        bool true_exits_loop =
            (current_loop != nullptr) && !current_loop->contains(exit_bb);
        int visit_count = true_exits_loop ? 0 : item.getLoopHeaderVisitCount();
        return visit_count;
    }
};
