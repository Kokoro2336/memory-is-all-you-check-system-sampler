#pragma once

#include <llvm/IR/Value.h>
#include <unordered_set>
#include "BindMap.h"
#include "MemoryRegion.h"
#include "PathConstraints.h"
#include "SymExpr.h"
#include "SymbolManager.h"
#include "TransferVisitor.h"

#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/BasicBlock.h"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegionPtr>;
class ProgramState {
   public:
    using ProgramStatePtr = std::shared_ptr<ProgramState>;

    MemoryRegionSet mallocatedRegions;
    PathConstraints pathConstraints;
    SymbolManager& SM;
    WorkList& workList;

    ProgramState(SymbolManager& SM, WorkList& workList)
        : SM(SM), workList(workList), tv_(*this) {}

    // env
    void envBind(llvm::Value* v, SymExprPtr&& expr) {
        env_.bind(v, std::move(expr));
    }
    void envUnbind(llvm::Value* v) { env_.unbind(v); }
    void envClear() { env_.clear(); }
    SymExprPtr envLookup(llvm::Value* v) { return env_.lookup(v); }

    // store
    void storeBind(const MemoryRegionPtr& region, const SymExprPtr& expr) {
        store_.bind(region, expr);
    }
    void storeUnbind(const MemoryRegionPtr& region) { store_.unbind(region); }
    void storeClear() { store_.clear(); }
    SymExprPtr storeLookup(const MemoryRegionPtr& region) {
        return store_.lookup(region);
    }

    SymExprPtr value2SymExpr(llvm::Value* V);

    void processBasicBlock(llvm::BasicBlock*);
    void processLoopHeader(llvm::BasicBlock*, llvm::Loop*);

   private:
    inline void transfer(llvm::Instruction& I);

    TransferVisitor tv_;
    BindMap<llvm::Value*, SymExprPtr> env_;
    BindMap<MemoryRegionPtr, SymExprPtr> store_;
};