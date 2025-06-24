#pragma once

#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <set>
#include <unordered_set>
#include "BindMap.h"
#include "Checker.h"
#include "MemoryRegion.h"
#include "Solver.h"
#include "SymExpr.h"

class WorkList;
class MemoryManager;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

   private:
    ConstraintNodePtr constraintHead_ = nullptr;

    BindMap<llvm::Value*, SymExprPtr> env_;
    ProgramStatePtr parent_ = nullptr;

    BindMap<IdType, SymExprPtr> store_;
    std::unordered_map<IdType, std::vector<ElementRegionPtr>> subRegionMap_;
    std::set<MemoryRegionPtr> mallocatedRegions_;
    std::set<MemoryRegionPtr> freedRegions_;
    const llvm::DataLayout& dataLayout_;

   public:
    // 复制构造函数
    explicit ProgramState(const llvm::DataLayout& dl) : dataLayout_(dl) {};
    ProgramState(const ProgramState& other) = default;
    [[nodiscard]] ProgramStatePtr addConstraint(
        const SymExprPtr& constraint) const {
        auto new_state = std::make_shared<ProgramState>(*this);
        new_state->constraintHead_ =
            std::make_shared<ConstraintNode>(constraint, constraintHead_);
        return new_state;
    }
    auto getConstraintHead() const { return constraintHead_; }
    void initializeGlobals(llvm::Module* M);
    // store map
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

    // freed map
    void setFreed(const MemoryRegionPtr& region) {
        freedRegions_.insert(region);
    }
    bool checkFreed(const MemoryRegionPtr& region) {
        return freedRegions_.find(region) != freedRegions_.end();
    }
    void clearFreedRegions() { freedRegions_.clear(); }
    void eraseFreedRegion(const MemoryRegionPtr& region) {
        freedRegions_.erase(region);
    }
    auto& getFreedRegions() const { return freedRegions_; }

    // malloced map
    void setMalloced(const MemoryRegionPtr& region) {
        mallocatedRegions_.insert(region);
    }
    bool checkMalloced(const MemoryRegionPtr& region) {
        return mallocatedRegions_.find(region) != mallocatedRegions_.end();
    }
    void clearMallocedRegions() { mallocatedRegions_.clear(); }
    void eraseMallocedRegion(const MemoryRegionPtr& region) {
        mallocatedRegions_.erase(region);
    }
    auto& getMallocedRegions() const { return mallocatedRegions_; }

    void addSubRegion(const MemoryRegionPtr& base,
                      const ElementRegionPtr& ele) {
        subRegionMap_[base->getId()].push_back(ele);
    }

    const std::vector<ElementRegionPtr>* getSubRegions(
        const MemoryRegionPtr& base) const {
        auto it = subRegionMap_.find(base->getId());
        if (it == subRegionMap_.end()) {
            return nullptr;
        }
        return &it->second;
    }

    std::vector<ElementRegionPtr>& getOrCreateSubRegions(
        const MemoryRegionPtr& base) {
        return subRegionMap_[base->getId()];
    }

    // env
    auto& getEnv() { return env_; }
    void envBind(llvm::Value* v, const SymExprPtr& expr) { env_.bind(v, expr); }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env_.lookup(v); }

    SymExprPtr value2SymExpr(llvm::Value* V);
    SymExprPtr value2SymExprOrNew(llvm::Value* V);

    // 通过offset symexpr来查找子区域
    // 对于在约束下相同的(如果添加了Range的话可能是Inside)的offset应该返回同一块子区域
    // MemoryRegionPtr findSubRegion(const MemoryRegionPtr& base,
    //                               const SymExprPtr& offset) {
    //     LOG_DEBUG("[findSubRegion] : offset : {} ", offset->toString());
    //     const auto* subs = memoryManager_.getSubRegions(base);
    //     if (subs)
    //         for (auto ptr : *subs) {
    //             auto ptr_offset = ptr->getOffset();
    //             if (isSame(ptr_offset, offset)) {
    //                 return ptr;
    //             }
    //         }
    //     return nullptr;
    // }
    // ElementRegionPtr findOrCreateElementRegion(
    //     const MemoryRegionPtr& base, const SymExprPtr& offset,
    //     const SymExprPtr& size, ElementRegion::ElementKind kind) {
    //     LOG_DEBUG("createElementRegion : offset : {} , size : {} ",
    //               offset->toString(), size->toString());
    //     auto ptr = findSubRegion(base, offset);
    //     if (ptr) {
    //         LOG_DEBUG("findSubRegion!");
    //         return std::dynamic_pointer_cast<ElementRegion>(ptr);
    //     }
    //     return MemoryRegionFactory::createElement(base, offset, size, kind);
    // }

    // Solver
    // void addPathConstraint(const SymExprPtr& expr) { solver_.add(expr); }

    // bool isFeasible() { return solver_.checkFeasible(); }
    // bool isFeasible(const SymExprPtr& expr) {
    //     return solver_.checkFeasible(expr);
    // }
    // void clearPathConstraints() { solver_.clear(); }

    // // Solver的应用
    // bool isSame(const SymExprPtr& lhs, const SymExprPtr& rhs) {
    //     if (lhs->isUnknown() != rhs->isUnknown()) {
    //         return false;  // 两个表达式的未知性必须相同
    //     }
    //     const auto& same_expr =
    //         SymExprFactory::createCompare(lhs, rhs, CompareSymExpr::Op::Eq);
    //     return isFeasible(same_expr);
    // }
    // bool isInside(const SymExprPtr& var, const RangeSymExprPtr& range) {
    //     const auto& inside_expr = SymExprFactory::createCompare(
    //         var, range->getLow(), CompareSymExpr::Op::Ge);
    //     const auto& inside_expr2 = SymExprFactory::createCompare(
    //         var, range->getHigh(), CompareSymExpr::Op::Le);
    //     return isFeasible(inside_expr) && isFeasible(inside_expr2);
    // }
};