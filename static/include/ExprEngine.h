#pragma once

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/Module.h>
#include "ProgramState.h"
#include "Solver.h"
#include "SymExpr.h"
#include "TransferVisitor.h"
#include "WorkItem.h"
#include "WorkList.h"

class ExprEngine {
   public:
    explicit ExprEngine(std::unique_ptr<llvm::Module>& M, int step = 6000)
        : M_(M.get()), step_(step) {
        DL = M_->getDataLayout();
        initializeGlobals();
    }
    explicit ExprEngine(llvm::Module* M, int step = 6000) : M_(M), step_(step) {
        DL = M_->getDataLayout();
        initializeGlobals();
    };
    llvm::DataLayout DL;

    llvm::Module* run(const std::string& start_name = "main");

    auto& getSolver() { return solver_; }
    auto& getCurrentItem() const { return currentItem_; }

    friend class TransferVisitor;

    std::unordered_set<const llvm::BasicBlock*> covered_blocks_;

   private:
    llvm::Module* M_;
    int step_;
#if defined(BFS)
    BFSWorkList workList_;
#elif defined(DFS)
    DFSWorkList workList_;
#elif defined(MPC)
    MPCWorkList workList_;
#else
    TieredWorkList workList_;
#endif
    ProgramState::ProgramStatePtr globalInitState_;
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
    ProgramState::ProgramStatePtr initializeFunctionParameters(
        llvm::Function* func, const ProgramState::ProgramStatePtr& state) const;

    void initializeGlobals();

    void addWork(const ProgramState::ProgramStatePtr& state,
                 const CallStack_t& callStack, llvm::BasicBlock* bb,
                 llvm::Function* currFunc, const int loopHeaderVisitCount = 0) {
        workList_.emplace(state, callStack, bb, currFunc, loopHeaderVisitCount);
    }
    void addWork(const ProgramState::ProgramStatePtr& state,
                 const CallStack_t& callStack, const WorkItemState& workState) {
        workList_.emplace(state, callStack, workState);
    }
    // 现在Solver由WorkList管理
    bool isFeasible(const SymExprPtr& expr) {
        return solver_.checkFeasible(expr);
    }
    bool isFeasible() { return solver_.checkFeasible(); }
};