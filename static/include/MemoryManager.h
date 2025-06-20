#pragma once

#include <set>
#include <unordered_map>
#include <vector>
#include "BindMap.h"
#include "Def.h"
#include "MemoryRegion.h"
#include "SymExpr.h"

/*
程序状态的内存管理器，用来管理分配/释放的内存，管理Store和子区域
*/

class ProgramState;
class MemoryManager {
   private:
    BindMap<IdType, SymExprPtr> store_;
    std::unordered_map<IdType, std::vector<ElementRegionPtr>> subRegionMap_;
    std::set<MemoryRegionPtr> mallocatedRegions_;
    std::set<MemoryRegionPtr> freedRegions_;

   public:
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
};