#pragma once

#include <llvm/IR/Value.h>
#include <unordered_set>
#include "Environment.h"
#include "MemoryRegion.h"
#include "PathConstraints.h"
#include "Store.h"
#include "SymExpr.h"
#include "TransferVisitor.h"

#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;
class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;
    Environment env;
    Store store;
    MemoryRegionSet mallocatedRegions;
    PathConstraints pathConstraints;
    SymbolManager& SM;
    WorkList& workList;

    ProgramState(SymbolManager& SM, WorkList& workList)
        : SM(SM), workList(workList), tv_(*this) {}

    // env
    void envBind(llvm::Value* v, SymExprPtr&& expr) {
        env.bind(v, std::move(expr));
    }
    void envUnbind(llvm::Value* v) { env.unbind(v); }
    void envClear() { env.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env.lookup(v); }

    // store
    void storeBind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store.bind(region, expr);
    }
    void storeUnbind(const MemoryRegionPtr& region) { store.unbind(region); }
    void storeClear() { store.clear(); }
    SymExprPtr storeLookup(const MemoryRegionPtr& region) {
        return store.lookup(region);
    }

    SymExprPtr value2SymExpr(llvm::Value* V);

    void processBasicBlock(llvm::BasicBlock*);
    void processLoopHeader(llvm::BasicBlock*, llvm::Loop*);

   private:
    inline void transfer(llvm::Instruction& I);
    TransferVisitor tv_;
};