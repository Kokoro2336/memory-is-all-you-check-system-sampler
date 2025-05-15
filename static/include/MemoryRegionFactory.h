#pragma once

#include "MemoryRegion.h"

class MemoryRegionFactory {
   public:
    virtual SymbolicRegionPtr createSymbolicRegion(
        const llvm::Instruction* inst, SymExprPtr size, bool isFreed) = 0;

    virtual SymbolicRegionPtr createSymbolicRegion(
        const llvm::Instruction* inst, SymExprPtr size) = 0;

    virtual VarRegionPtr createVarRegion(const llvm::Value* v,
                                         SymExprPtr size) = 0;
    virtual ElementRegionPtr createElementRegion(MemoryRegionPtr base,
                                                 SymExprPtr offset,
                                                 SymExprPtr size) = 0;
    virtual GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* v,
                                               SymExprPtr size) = 0;
};

using MemoryRegionFactoryPtr = std::shared_ptr<MemoryRegionFactory>;

// Default implementation of MemoryRegionFactory

class DefaultMemoryRegionFactory : public MemoryRegionFactory {
   public:
    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           SymExprPtr size,
                                           bool isFreed) override {
        return std::make_shared<SymbolicRegion>(inst, size, isFreed);
    }
    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           SymExprPtr size) override {
        return std::make_shared<SymbolicRegion>(inst, size);
    }
    VarRegionPtr createVarRegion(const llvm::Value* v,
                                 SymExprPtr size) override {
        return std::make_shared<VarRegion>(v, size);
    }
    ElementRegionPtr createElementRegion(MemoryRegionPtr base,
                                         SymExprPtr offset,
                                         SymExprPtr size) override {

        auto ptr = std::make_shared<ElementRegion>(base, offset, size);
        base->addSubRegion(ptr);
        return ptr;
    }
    GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* v,
                                       SymExprPtr size) override {
        return std::make_shared<GlobalRegion>(v, size);
    }
};