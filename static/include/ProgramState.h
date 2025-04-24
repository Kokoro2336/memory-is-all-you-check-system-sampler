#pragma once

#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <unordered_set>
#include <vector>
#include "BindMap.h"
#include "Checker.h"
#include "Log.h"
#include "MemoryRegion.h"
#include "MemoryRegionFactory.h"
#include "PathConstraints.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "SymbolManager.h"
#include "TransferVisitor.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

    MemoryRegionSet mallocatedRegions;
    llvm::DataLayout& DL;

    explicit ProgramState(llvm::DataLayout& DL)
        : DL(DL), ptrChecker_(*this), tv_(*this) {}

    // 复制构造函数
    ProgramState(const ProgramState& other)
        : DL(other.DL),
          ptrChecker_(*this),
          pathConstraints_(other.pathConstraints_),
          tv_(*this),
          exprFactory_(other.exprFactory_),
          regionFactory_(other.regionFactory_),
          checkerResults_(other.checkerResults_) {
        for (const auto& constraint : pathConstraints_.GetConstraints()) {
            solver_.add(constraint);
        }
        for (const auto& [id, expr] : other.store_.getMap()) {
            store_.bind(id, expr);
        }
        for (const auto& [v, expr] : other.env_.getMap()) {
            env_.bind(v, expr);
        }
    }

    // env
    auto& getEnv() { return env_; }
    void envBind(llvm::Value* v, const SymExprPtr& expr) {
        env_.bind(v, expr);
        LOG_INFO << "envBind: " << v << " -> " << expr->toString() << expr.get()
                 << "with env ptr :" << &env_;
    }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env_.lookup(v); }

    // store
    void storeBind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store_.bind(region->getId(), expr);
    }
    void storeUnbind(const MemoryRegionPtr& region) {
        store_.unbind(region->getId());
    }
    void storeClear() { store_.clear(); }
    SymExprPtr storeLookup(const MemoryRegionPtr& region) {
        return store_.lookup(region->getId());
    }

    // Symexpr

    ConstSymExprPtr createConst(ConstType value) {
        return exprFactory_->createConst(value);
    }

    VarSymExprPtr createVar(const std::string& name) {
        return exprFactory_->createVar(name);
    }

    BinarySymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                                  BinarySymExpr::Op op) {
        return exprFactory_->createBinary(lhs, rhs, op);
    }

    CompareSymExprPtr createCompare(const CompareSymExprPtr& cond,
                                    bool isTrue) {
        return exprFactory_->createCompare(cond, isTrue);
    }

    CompareSymExprPtr createCompare(const SymExprPtr& lhs,
                                    const SymExprPtr& rhs,
                                    CompareSymExpr::Op op) {
        return exprFactory_->createCompare(lhs, rhs, op);
    }

    RangeSymExprPtr createRange(const SymExprPtr& lhs, const SymExprPtr& rhs) {
        return exprFactory_->createRange(lhs, rhs);
    }

    LocSymExprPtr createLoc(const MemoryRegionPtr& region) {
        return exprFactory_->createLoc(region);
    }
    // 查找，或返回常量，如果没找到返回nullptr
    SymExprPtr value2SymExpr(llvm::Value* V);
    // 查找，或返回常量，如果没找到返回新的VarSymExpr(即无法确定值的符号表达式)
    SymExprPtr value2SymExprOrNew(llvm::Value* V);

    // MemoryRegion

    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           const SymExprPtr& size) {
        return regionFactory_->createSymbolicRegion(inst, size);
    }
    VarRegionPtr createVarRegion(const llvm::Value* v, const SymExprPtr& size) {
        return regionFactory_->createVarRegion(v, size);
    }
    ElementRegionPtr createElementRegion(const MemoryRegionPtr& base,
                                         const SymExprPtr& offset,
                                         const SymExprPtr& size) {
        return regionFactory_->createElementRegion(base, offset, size);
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

    void addCheckerResult(const CheckerResult& result) {
        checkerResults_.emplace_back(result);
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

    void transfer(llvm::Instruction& I);

   private:
    Solver solver_;
    PtrChecker ptrChecker_;
    PathConstraints pathConstraints_;
    TransferVisitor tv_;
    BindMap<llvm::Value*, SymExprPtr> env_;
    BindMap<int, SymExprPtr> store_;
    SymExprFactoryPtr exprFactory_ = std::make_shared<DefaultSymExprFactory>();
    MemoryRegionFactoryPtr regionFactory_ =
        std::make_shared<DefaultMemoryRegionFactory>();
    std::vector<CheckerResult> checkerResults_;
};