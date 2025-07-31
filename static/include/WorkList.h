#pragma once

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/Module.h>
#include <map>
#include <queue>
#include <stack>
#include "ProgramState.h"
#include "Solver.h"
#include "SymExpr.h"
#include "TransferVisitor.h"
#include "WorkItem.h"
#include "config.h"

class WorkList {
   public:
    explicit WorkList(std::unique_ptr<llvm::Module>& M) : M_(std::move(M)) {
        DL = M_->getDataLayout();
        initializeGlobals();
    };
    llvm::DataLayout DL;

    std::unique_ptr<llvm::Module> run(const std::string& start_name = "main");

    friend class TransferVisitor;

   private:
    std::unique_ptr<llvm::Module> M_;
    std::stack<WorkItem> workList_;
    ProgramState::ProgramStatePtr globalInitState_;
    std::map<llvm::Function*, llvm::LoopInfo> loopInfoCache_;
    std::map<llvm::Function*, llvm::DominatorTree> dominatorTreeCache_;
    WorkItem currentItem_;
    Solver solver_;
    TransferVisitor transferVisitor_{*this};
    std::string currentInstructionDebugInfo_;  // 用于debug

    void processWorkItem(WorkItem& item);
    void processLoopHeader(WorkItem& item, llvm::Loop* l);
    void analyzeEntryPointFunctions();
    void analyzeFromEntryFunction(const std::string& start_name);
    void analyzeFunction(llvm::Function* func);
    std::vector<llvm::Function*> findEntryPointFunctions();
    void initializeFunctionParameters(
        llvm::Function* func, const ProgramState::ProgramStatePtr& state) const;

    void initializeGlobals();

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

    void addWork(const ProgramState::ProgramStatePtr& state,
                 const WorkItem::CallStack_t& callStack, llvm::BasicBlock* bb,
                 llvm::Function* currFunc, const int loopHeaderVisitCount = 0) {
        workList_.emplace(state, callStack, bb, currFunc, loopHeaderVisitCount);
    }
    void addWork(const ProgramState::ProgramStatePtr& state,
                 const WorkItem::CallStack_t& callStack,
                 const WorkItemState& workState) {
        workList_.emplace(state, callStack, workState);
    }
    // 现在Solver由WorkList管理
    Solver& getSolver() { return solver_; }
    bool isFeasible(const SymExprPtr& expr) {
        return solver_.checkFeasible(expr);
    }
    bool isFeasible() { return solver_.checkFeasible(); }
    int getVisitCountWhenLeavingBasicBlock(WorkItem& item,
                                           llvm::BasicBlock* exit_bb,
                                           bool unknown = false) {
        llvm::Loop* current_loop =
            getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        // 如果当前基本块不在循环中，直接返回0
        if (current_loop == nullptr)
            return 0;
        bool true_exits_loop = !current_loop->contains(exit_bb);
        if (true_exits_loop) {
            // 如果跳出循环，也返回0
            return 0;
        }
        int visit_count = item.getLoopHeaderVisitCount();
        return unknown ? visit_count +
                             (CONFIG.program_config.max_loop_times / 3 + 1)
                       : visit_count;
    }
    static llvm::BasicBlock* getNaturalLoopExit(llvm::Loop* loop);
};
