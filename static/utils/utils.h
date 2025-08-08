#pragma once

#include <llvm/IR/DebugInfoMetadata.h>
#include <llvm/IR/Instruction.h>
#include "Solver.h"
#include "SymExpr.h"

// 获取指针的内存区域，如果不是LocSymExpr类型，则返回nullptr
MemoryRegionPtr getLocFromPtr(const SymExprPtr& ptr);
// 获取debugInfo
std::string getInstructionWithDebugInfo(const llvm::Instruction* inst);
// 检查两个SymExpr是否相同
bool isSame(const SymExprPtr& lhs, const SymExprPtr& rhs, Solver& solver);

// 递归解析DIType获取基本具体类型的大小(字节)
inline uint64_t getBaseTypeSize(llvm::DIType* type) {
    if (!type)
        return 0;
    while (auto* derived_type = llvm::dyn_cast<llvm::DIDerivedType>(type)) {
        type = derived_type->getBaseType();
        if (!type)
            return 0;
    }
    // 现在type时DICompositeType或DIBasicType
    if (auto* composite_type = llvm::dyn_cast<llvm::DICompositeType>(type)) {
        // 复合类型，返回其大小
        return composite_type->getSizeInBits() / 8;  // 转换为字节
    }
    if (auto* basic_type = llvm::dyn_cast<llvm::DIBasicType>(type)) {
        // 基本类型，直接返回大小
        return basic_type->getSizeInBits() / 8;  // 转换为字节
    }
    return 0;
}