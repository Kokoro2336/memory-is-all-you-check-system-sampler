#pragma once

#include <llvm/IR/BasicBlock.h>
#include <unordered_set>
#include "Environment.h"
#include "MemoryRegion.h"
#include "PathConstraints.h"
#include "Store.h"
#include "SymbolManager.h"
#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"
#include "unordered_set"

class WorkList;
using MemoryRegionSet = std::unordered_set<MemoryRegion::MemoryRegionPtr>;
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
        : SM(SM), workList(workList) {}

    void processBasicBlock(llvm::BasicBlock*);
    void processLoopHeader(llvm::BasicBlock*, llvm::Loop*);
};