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
};