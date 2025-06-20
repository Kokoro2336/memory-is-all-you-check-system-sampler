#pragma once

#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <unordered_set>
#include "BindMap.h"
#include "Checker.h"
#include "Log.h"
#include "MemoryManager.h"
#include "MemoryRegion.h"
#include "MemoryRegionFactory.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "SymbolManager.h"
#include "TransferVisitor.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
class MemoryManager;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

   private:
    Solver solver_;
    TransferVisitor tv_;
    BindMap<llvm::Value*, SymExprPtr> env_;
    // 调用者状态
    ProgramStatePtr parent_ = nullptr;
    MemoryManager memoryManager_;

   public:
    const llvm::DataLayout& DL;
    explicit ProgramState(const llvm::DataLayout& DL) : tv_(*this), DL(DL) {}

    // 复制构造函数
    ProgramState(const ProgramState& other)
        : solver_(other.solver_),
          tv_(*this),
          env_(other.env_),
          parent_(other.parent_),
          memoryManager_(other.memoryManager_),
          DL(other.DL) {}
    // env
    auto& getEnv() { return env_; }
    void envBind(llvm::Value* v, const SymExprPtr& expr) { env_.bind(v, expr); }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env_.lookup(v); }

    // 查找，或返回常量，如果没找到返回nullptr
    SymExprPtr value2SymExpr(llvm::Value* V);
    // 查找，或返回常量，如果没找到返回新的VarSymExpr(即无法确定值的符号表达式)
    SymExprPtr value2SymExprOrNew(llvm::Value* V);

    // MemoryRegion

    MemoryManager& getMemoryManager() { return memoryManager_; }

    // 通过offset symexpr来查找子区域
    // 对于在约束下相同的(如果添加了Range的话可能是Inside)的offset应该返回同一块子区域
    MemoryRegionPtr findSubRegion(const MemoryRegionPtr& base,
                                  const SymExprPtr& offset) {
        LOG_DEBUG("[findSubRegion] : offset : {} ", offset->toString());
        const auto* subs = memoryManager_.getSubRegions(base);
        if (subs)
            for (auto ptr : *subs) {
                auto ptr_offset = ptr->getOffset();
                if (isSame(ptr_offset, offset)) {
                    return ptr;
                }
            }
        return nullptr;
    }
    ElementRegionPtr findOrCreateElementRegion(
        const MemoryRegionPtr& base, const SymExprPtr& offset,
        const SymExprPtr& size, ElementRegion::ElementKind kind) {
        LOG_DEBUG("createElementRegion : offset : {} , size : {} ",
                  offset->toString(), size->toString());
        auto ptr = findSubRegion(base, offset);
        if (ptr) {
            LOG_DEBUG("findSubRegion!");
            return std::dynamic_pointer_cast<ElementRegion>(ptr);
        }
        return MemoryRegionFactory::createElement(base, offset, size, kind);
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
        if (lhs->isUnknown() != rhs->isUnknown()) {
            return false;  // 两个表达式的未知性必须相同
        }
        const auto& same_expr =
            SymExprFactory::createCompare(lhs, rhs, CompareSymExpr::Op::Eq);
        return isFeasible(same_expr);
    }
    bool isInside(const SymExprPtr& var, const RangeSymExprPtr& range) {
        const auto& inside_expr = SymExprFactory::createCompare(
            var, range->getLow(), CompareSymExpr::Op::Ge);
        const auto& inside_expr2 = SymExprFactory::createCompare(
            var, range->getHigh(), CompareSymExpr::Op::Le);
        return isFeasible(inside_expr) && isFeasible(inside_expr2);
    }

    void transfer(llvm::Instruction& I) { tv_.visit(I); }
};