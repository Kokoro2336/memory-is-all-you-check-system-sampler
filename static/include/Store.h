#pragma once

#include <llvm/ADT/DenseMap.h>
#include "MemoryRegion.h"
#include "SymExpr.h"
class Store {
   public:
    llvm::DenseMap<MemoryRegionPtr, SymExprPtr> store;
    void Bind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store[region] = expr;
    }
    SymExprPtr Lookup(const MemoryRegionPtr& region) {
        auto it = store.find(region);
        if (it != store.end()) {
            return it->second;
        }
        return nullptr;
    }
    void Unbind(const MemoryRegionPtr& region) {
        auto it = store.find(region);
        if (it != store.end()) {
            store.erase(it);
        }
    }
    void Clear() { store.clear(); }
};