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
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "SymbolManager.h"
#include "TransferVisitor.h"
#include "def.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

    MemoryRegionSet mallocatedRegions;
    const llvm::DataLayout& DL;

    explicit ProgramState(const llvm::DataLayout& DL)
        : DL(DL), ptrChecker_(*this), tv_(*this) {}

    // 复制构造函数
    ProgramState(const ProgramState& other)
        : DL(other.DL),
          solver_(other.solver_),
          ptrChecker_(*this),
          tv_(*this),
          env_(other.env_),
          store_(other.store_),
          exprFactory_(other.exprFactory_),
          regionFactory_(other.regionFactory_),
          checkerResults_(other.checkerResults_) {}

    // env
    auto& getEnv() { return env_; }
    void envBind(llvm::Value* v, const SymExprPtr& expr) { env_.bind(v, expr); }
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

    SymExprPtr createConst(ConstType value) {
        return exprFactory_->createConst(value);
    }

    SymExprPtr createVar(const std::string& name) {
        return exprFactory_->createVar(name);
    }

    SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                            BinarySymExpr::Op op) {
        return exprFactory_->createBinary(lhs, rhs, op);
    }

    SymExprPtr createCompare(const CompareSymExprPtr& cond, bool isTrue) {
        return exprFactory_->createCompare(cond, isTrue);
    }

    SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                             CompareSymExpr::Op op) {
        return exprFactory_->createCompare(lhs, rhs, op);
    }

    SymExprPtr createRange(const SymExprPtr& lhs, const SymExprPtr& rhs) {
        return exprFactory_->createRange(lhs, rhs);
    }

    SymExprPtr createLoc(const MemoryRegionPtr& region) {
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
    GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* v,
                                       const SymExprPtr& size) {
        return regionFactory_->createGlobalRegion(v, size);
    }
    ElementRegionPtr createElementRegion(const MemoryRegionPtr& base,
                                         const SymExprPtr& offset,
                                         const SymExprPtr& size) {

        LOG_DEBUG("createElementRegion : offset : {} , size : {} ",
                  offset->toString(), size->toString());
        auto ptr = findSubRegion(base, offset);
        if (ptr) {
            LOG_DEBUG("findSubRegion!");
            return std::dynamic_pointer_cast<ElementRegion>(ptr);
        }
        return regionFactory_->createElementRegion(base, offset, size);
    }

    // 初始化模块中的所有全局变量
    void initializeGlobals(llvm::Module* M);

    // Solver
    void addPathConstraint(const SymExprPtr& expr) { solver_.add(expr); }

    bool isFeasible() { return solver_.checkFeasible(); }
    bool isFeasible(const SymExprPtr& expr) {
        return solver_.checkFeasible(expr);
    }
    void clearPathConstraints() { solver_.clear(); }

    // Solver的应用
    bool isSame(const SymExprPtr& lhs, const SymExprPtr& rhs) {
        const auto& same_expr = createCompare(lhs, rhs, CompareSymExpr::Op::Eq);
        return isFeasible(same_expr);
    }
    bool isInside(const SymExprPtr& var, const RangeSymExprPtr& range) {
        const auto& inside_expr =
            createCompare(var, range->getLow(), CompareSymExpr::Op::Ge);
        const auto& inside_expr2 =
            createCompare(var, range->getHigh(), CompareSymExpr::Op::Le);
        return isFeasible(inside_expr) && isFeasible(inside_expr2);
    }

    // 通过offset symexpr来查找子区域
    // 对于在约束下相同的(如果添加了Range的话可能是Inside)的offset应该返回同一块子区域
    MemoryRegionPtr findSubRegion(const MemoryRegionPtr& base,
                                  const SymExprPtr& offset) {
        LOG_DEBUG("findSubRegion : offset : {} ", offset->toString());
        auto sub =
            base->findSubRegions([this, &offset](const ElementRegionPtr& sub) {
                auto sub_offset = sub->getOffset();
                if (isSame(sub_offset, offset)) {
                    return true;
                }
                // 可能是范围
                if (auto range =
                        std::dynamic_pointer_cast<RangeSymExpr>(sub_offset)) {
                    return isInside(offset, range);
                }
                return false;
            });
        return sub;
    }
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
    TransferVisitor tv_;
    BindMap<llvm::Value*, SymExprPtr> env_;
    BindMap<IdType, SymExprPtr> store_;
    SymExprFactoryPtr exprFactory_ = std::make_shared<SimplifySymExprFactory>();
    MemoryRegionFactoryPtr regionFactory_ =
        std::make_shared<DefaultMemoryRegionFactory>();
    std::vector<CheckerResult> checkerResults_;
};