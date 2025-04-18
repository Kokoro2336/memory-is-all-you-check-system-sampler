#pragma once

#include <llvm/ADT/DenseMap.h>
#include "MemoryRegion.h"
#include "SymExpr.h"
class Store {
   public:
    llvm::DenseMap<MemoryRegion::MemoryRegionPtr, SymExpr::SymExprPtr> store;
    void Bind(MemoryRegion::MemoryRegionPtr region, SymExpr::SymExprPtr expr) {
        store[region] = expr;
    }
    SymExpr::SymExprPtr Lookup(MemoryRegion::MemoryRegionPtr region) {
        auto it = store.find(region);
        if (it != store.end()) {
            return it->second;
        }
        return nullptr;
    }
    void Unbind(MemoryRegion::MemoryRegionPtr region) {
        auto it = store.find(region);
        if (it != store.end()) {
            store.erase(it);
        }
    }
    void Clear() { store.clear(); }
};