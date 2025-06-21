#pragma once

#include <llvm/IR/Instruction.h>
#include "ProgramState.h"
#include "Solver.h"
#include "SymExpr.h"

// 获取指针的内存区域，如果不是LocSymExpr类型，则返回nullptr
MemoryRegionPtr getLocFromPtr(const SymExprPtr& ptr);
// 获取debugInfo
std::string getInstructionWithDebugInfo(const llvm::Instruction* inst);
// 检查两个SymExpr是否相同
bool isSame(const SymExprPtr& lhs, const SymExprPtr& rhs, Solver& solver);

MemoryRegionPtr findSubRegion(const MemoryRegionPtr& base,
                              const SymExprPtr& offset, ProgramState& ps_,
                              Solver& solver);

ElementRegionPtr findOrCreateElementRegion(const MemoryRegionPtr& base,
                                           const SymExprPtr& offset,
                                           const SymExprPtr& size,
                                           ElementRegion::ElementKind kind,
                                           ProgramState& ps_, Solver& solver);
