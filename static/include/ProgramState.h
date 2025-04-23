#pragma once

#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <unordered_set>
#include <vector>
#include "BindMap.h"
#include "Checker.h"
#include "MemoryRegion.h"
#include "MemoryRegionFactory.h"
#include "PathConstraints.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "SymbolManager.h"
#include "TransferVisitor.h"
#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

    MemoryRegionSet mallocatedRegions;
    WorkList& workList;
    llvm::DataLayout& DL;

    ProgramState(WorkList& workList, llvm::DataLayout& DL)
        : workList(workList), DL(DL), ptrChecker_(*this), tv_(*this) {}

    // env
    void envBind(llvm::Value* v, SymExprPtr&& expr) {
        env_.bind(v, std::move(expr));
    }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env_.lookup(v); }

    // store
    void storeBind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store_.bind(region, expr);
    }
    void storeUnbind(const MemoryRegionPtr& region) { store_.unbind(region); }
    void storeClear() { store_.clear(); }
    SymExprPtr storeLookup(const MemoryRegionPtr& region) {
        return store_.lookup(region);
    }

    // Symexpr

    ConstSymExprPtr createConst(ConstType value) {
        return exprFactory_->createConst(value);
    }
    VarSymExprPtr createVar(std::string name) {
        return exprFactory_->createVar(std::move(name));
    }
    BinarySymExprPtr createBinary(SymExprPtr lhs, SymExprPtr rhs,
                                  BinarySymExpr::Op op) {
        return exprFactory_->createBinary(std::move(lhs), std::move(rhs), op);
    }
    CompareSymExprPtr createCompare(SymExprPtr lhs, SymExprPtr rhs,
                                    CompareSymExpr::Op op) {
        return exprFactory_->createCompare(std::move(lhs), std::move(rhs), op);
    }
    RangeSymExprPtr createRange(SymExprPtr lhs, SymExprPtr rhs) {
        return exprFactory_->createRange(std::move(lhs), std::move(rhs));
    }
    LocSymExprPtr createLoc(MemoryRegionPtr region) {
        return exprFactory_->createLoc(std::move(region));
    }
    // 查找，或返回常量，如果没找到返回nullptr
    SymExprPtr value2SymExpr(llvm::Value* V);
    // 查找，或返回常量，如果没找到返回新的VarSymExpr(即无法确定值的符号表达式)
    SymExprPtr value2SymExprOrNew(llvm::Value* V);

    // MemoryRegion

    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           SymExprPtr size) {
        return regionFactory_->createSymbolicRegion(inst, std::move(size));
    }
    VarRegionPtr createVarRegion(const llvm::Value* v, SymExprPtr size) {
        return regionFactory_->createVarRegion(v, std::move(size));
    }
    ElementRegionPtr createElementRegion(MemoryRegionPtr base,
                                         SymExprPtr offset, SymExprPtr size) {
        return regionFactory_->createElementRegion(
            std::move(base), std::move(offset), std::move(size));
    }

    // Solver
    void addPathConstraint(const SymExprPtr& expr) {
        pathConstraints_.push(expr);
        solver_.add(SYMCACHE().getZ3Expr(expr));
    }

    bool isFeasible() { return solver_.checkFeasible(); }
    bool isFeasible(const SymExprPtr& expr) {
        return solver_.checkFeasible(SYMCACHE().getZ3Expr(expr));
    }

    void clearPathConstraints() {
        pathConstraints_.clearConstraints();
        solver_.clear();
    }

    // clone & fork
    // wait to implement

    // checker

    void addCheckerResult(CheckerResult&& result) {
        checkerResults_.emplace_back(std::move(result));
    }
    bool checkLoad(const llvm::Instruction* inst, const SymExprPtr& ptr,
                   const SymExprPtr& accessSize = nullptr) {
        return ptrChecker_.checkLoadPtr(ptr, inst, accessSize);
    }
    bool checkStore(const llvm::Instruction* inst, const SymExprPtr& ptr,
                    const SymExprPtr& accessSize = nullptr) {
        return ptrChecker_.checkStorePtr(ptr, inst, accessSize);
    }
    bool checkFree(const llvm::Instruction* inst, const SymExprPtr& ptr,
                   const SymExprPtr& accessSize = nullptr) {
        return ptrChecker_.checkFreePtr(ptr, inst, accessSize);
    }
    bool checkPtr(const llvm::Instruction* inst, const SymExprPtr& ptr,
                  CheckFlag flags, const SymExprPtr& accessSize = nullptr) {
        return ptrChecker_.checkPointer(ptr, flags, inst, accessSize);
    }

    void processBasicBlock(llvm::BasicBlock*);
    void processLoopHeader(llvm::BasicBlock*, llvm::Loop*);

   private:
    inline void transfer(llvm::Instruction& I);

    Solver solver_;
    PtrChecker ptrChecker_;
    PathConstraints pathConstraints_;
    TransferVisitor tv_;
    BindMap<llvm::Value*, SymExprPtr> env_;
    BindMap<MemoryRegionPtr, SymExprPtr> store_;
    SymExprFactoryPtr exprFactory_ = std::make_shared<DefaultSymExprFactory>();
    MemoryRegionFactoryPtr regionFactory_ =
        std::make_shared<DefaultMemoryRegionFactory>();
    std::vector<CheckerResult> checkerResults_;
};