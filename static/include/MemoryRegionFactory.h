#pragma once

#include <llvm/IR/Instruction.h>
#include "MemoryRegion.h"

class MemoryRegionFactory {
   public:
    static SymbolicRegionPtr createSymbolic(llvm::Instruction* allocInst,
                                            const SymExprPtr& size) {
        return std::make_shared<SymbolicRegion>(allocInst, size);
    }
    static VarRegionPtr createVar(const llvm::Value* var,
                                  const SymExprPtr& size) {
        return std::make_shared<VarRegion>(var, size);
    }
    static GlobalRegionPtr createGlobal(const llvm::GlobalVariable* var,
                                        const SymExprPtr& size) {
        return std::make_shared<GlobalRegion>(var, size);
    }
    static ElementRegionPtr createElement(const MemoryRegionPtr& base,
                                          const SymExprPtr& offset,
                                          const SymExprPtr& size,
                                          MemoryRegion::ElementKind kind) {
        return std::make_shared<ElementRegion>(base, offset, size, kind);
    }
    static FunctionRegionPtr createFunction(const llvm::Function* func,
                                            const SymExprPtr& size) {
        return std::make_shared<FunctionRegion>(func, size);
    }
};
