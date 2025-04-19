#pragma once

#include <llvm/ADT/DenseMap.h>
#include "MemoryRegion.h"
#include "SymExpr.h"
class Store {
   public:
    llvm::DenseMap<MemoryRegionPtr, SymExprPtr> store;
    void bind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store[region] = expr;
    }
    SymExprPtr lookup(const MemoryRegionPtr& region) {
        auto it = store.find(region);
        if (it != store.end()) {
            return it->second;
        }
        return nullptr;
    }
    void unbind(const MemoryRegionPtr& region) {
        auto it = store.find(region);
        if (it != store.end()) {
            store.erase(it);
        }
    }
    void clear() { store.clear(); }
};