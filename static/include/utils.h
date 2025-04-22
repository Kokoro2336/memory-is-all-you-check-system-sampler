#pragma once

#include <llvm/IR/Instruction.h>
#include "SymExpr.h"

// 获取指针的内存区域，如果不是LocSymExpr类型，则返回nullptr
MemoryRegionPtr getLocFromPtr(const SymExprPtr& ptr);
std::string getInstructionWithDebugInfo(const llvm::Instruction* inst);