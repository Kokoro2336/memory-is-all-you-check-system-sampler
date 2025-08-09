#pragma once

#include <llvm/IR/DataLayout.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <set>
#include <unordered_set>
#include "BindMap.h"
#include "Checker.h"
#include "Def.h"
#include "Log.h"
#include "MemoryRegion.h"
#include "Solver.h"
#include "SymExpr.h"

using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;

class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

   private:
    /* 
     *  采取分层式状态策略，当进行函数调用时，创建一个新的状态，这个状态初始时只有参数绑定，其他状态通过parent_从父状态继承
     *  这种继承关系只可读不可写，所有修改在当前状态下进行
     *  当函数返回时，需要收集所有 "esacpe" 到父状态的符号并合并到父状态
     *  这种合并策略可以减少程序中的符号数量，避免过多的符号导致性能问题
    */

    ProgramStatePtr parent_ = nullptr;
    ConstraintNodePtr constraintHead_ = nullptr;
    std::set<MemoryRegionPtr> escapedMemRegions_;  // 存储所有 "逃逸" 的内存区域

    BindMap<llvm::Value*, SymExprPtr> env_;
    BindMap<MemoryRegionPtr, SymExprPtr> store_;

    std::set<MemoryRegionPtr> mallocatedRegions_;
    std::set<MemoryRegionPtr> freedRegions_;
    const llvm::DataLayout& dataLayout_;

   public:
    // 复制构造函数
    explicit ProgramState(const llvm::DataLayout& dl) : dataLayout_(dl) {};
    // 通过父状态的构造函数
    explicit ProgramState(const ProgramStatePtr& parent)
        : parent_(parent),
          constraintHead_(parent->constraintHead_),
          freedRegions_(parent->freedRegions_),
          dataLayout_(parent->dataLayout_) {}

    ProgramState(const ProgramState& other) = default;
    [[nodiscard]] ProgramStatePtr addConstraint(
        const SymExprPtr& constraint) const {
        auto new_state = std::make_shared<ProgramState>(*this);
        new_state->constraintHead_ =
            std::make_shared<ConstraintNode>(constraint, constraintHead_);
        return new_state;
    }
    [[nodiscard]] ProgramStatePtr mergeToParent() const {
        auto new_state = std::make_shared<ProgramState>(*parent_);
        // 合并env和store
        new_state->store_.merge(store_);
        new_state->env_.merge(env_);
        // 更新约束
        new_state->constraintHead_ = constraintHead_;
        // 合并 malloced 和 freed 区域
        for (const auto& region : mallocatedRegions_) {
            // 如果逃逸了就合并
            if (escapedMemRegions_.contains(region) &&
                !freedRegions_.contains(region)) {
                new_state->mallocatedRegions_.insert(region);
            }
        }
        new_state->freedRegions_.insert(freedRegions_.begin(),
                                        freedRegions_.end());
        return new_state;
    }
    auto getConstraintHead() const { return constraintHead_; }
    void initializeGlobals(llvm::Module* M);
    // store map
    void storeBind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store_.bind(region, expr);
    }
    void storeUnbind(const MemoryRegionPtr& region) { store_.unbind(region); }
    void storeClear() { store_.clear(); }

    SymExprPtr storeLookup(const MemoryRegionPtr& region) {
        // 首先从本地 store 中查找
        if (auto ret = store_.lookup(region)) {
            return ret;
        }
        // 如果没有找到，则从父状态中查找
        LOG_INFO("Looking up region {} in parent state", region->toString());
        return parent_ ? parent_->storeLookup(region) : nullptr;
    }

    auto& getStore() { return store_.getMap(); }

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

    // env
    auto& getEnv() { return env_; }
    void envBind(llvm::Value* v, const SymExprPtr& expr) { env_.bind(v, expr); }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    auto& getEnvMap() { return env_.getMap(); }
    SymExprPtr envLookup(llvm::Value* v) {
        // 首先从本地 env 中查找
        if (auto ret = env_.lookup(v)) {
            return ret;
        }
        // 如果没有找到，则从父状态中查找
        return parent_ ? parent_->envLookup(v) : nullptr;
    }

    SymExprPtr value2SymExpr(llvm::Value* V);
    SymExprPtr value2SymExprOrNew(llvm::Value* V);

    // 标记外部可见的内存
    void markEscaping(const MemoryRegionPtr& region) {
        LOG_INFO("Marking region {} as escaping", region->toString());
        escapedMemRegions_.insert(region);
    }
    const std::set<MemoryRegionPtr>& getEscapedMemRegions() const {
        return escapedMemRegions_;
    }
    bool checkEscaped(const MemoryRegionPtr& region) const {
        return escapedMemRegions_.contains(region);
    }
    // 清除所有 "死" 符号，这些符号不应该被合并到父状态中
    void cleanDeadSymbols(llvm::Value* ret);
    void markReachableRegions(
        const MemoryRegionPtr& region,
        std::unordered_map<MemoryRegionPtr, std::vector<MemoryRegionPtr>>&
            subregion_map,
        std::unordered_set<MemoryRegionPtr>& live_regions);
};