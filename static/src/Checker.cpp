#include "Checker.h"
#include <memory>
#include "Log.h"
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "utils.h"

namespace {

void reportAndAdd(ProgramState& state, CheckerResult& result) {
    result.report();
    state.addCheckerResult(std::move(result));
}  // namespace
}  // namespace
// 主检查接口 - 根据传入的检查标志执行相应检查
void CheckerResult::report() const {
    // 这里可以添加日志记录或其他处理
    if (this->status == CheckerStatus::Error) {
        LOG_ERROR << this->message << " "
                  << getInstructionWithDebugInfo(this->instruction);
    } else if (this->status == CheckerStatus::Warning) {
        LOG_WARN << this->message << " "
                 << getInstructionWithDebugInfo(this->instruction);
    }
}

bool PtrChecker::checkPointer(const SymExprPtr& ptr, CheckFlag flags,
                              const llvm::Instruction* inst,
                              const SymExprPtr& accessSize) {
    // 必须检查致命错误（会导致程序崩溃）
    auto result = checkNull(ptr, inst);
    if (result.status != CheckerStatus::Success) {
        reportAndAdd(state_, result);
        return false;  // 立即返回
    }

    result = checkIsPtr(ptr, inst);
    if (result.status != CheckerStatus::Success) {
        reportAndAdd(state_, result);
        return false;
    }

    // 获取内存区域，如果前面检查没有通过，不会执行到这里
    auto region = getLocFromPtr(ptr);
    if (!region) {
        auto result = CheckerResult::Error("Ptr unbind memory region", inst);
        reportAndAdd(state_, result);
        return false;  // 立即返回
    }

    if (flags & UseAfterFreeFlag) {
        auto result = checkUseAfterFree(region, inst);
        if (result.status != CheckerStatus::Success) {
            reportAndAdd(state_, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & DoubleFreeFlag) {
        auto result = checkDoubleFree(region, inst);
        if (result.status != CheckerStatus::Success) {
            reportAndAdd(state_, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & HeapOverflowFlag) {
        auto result = checkHeapOverflow(region, inst, accessSize);
        if (result.status != CheckerStatus::Success) {
            reportAndAdd(state_, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    return true;
}

// 各类具体检查方法
CheckerResult PtrChecker::checkNull(const SymExprPtr& ptr,
                                    const llvm::Instruction* inst) {
    if (!ptr) {
        return CheckerResult::Error("Null pointer dereference", inst);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkIsPtr(const SymExprPtr& ptr,
                                     const llvm::Instruction* inst) {
    if (ptr->getKind() != SymExpr::Kind::Loc) {
        return CheckerResult::Error("Not a pointer type", inst);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkUseAfterFree(const MemoryRegionPtr& region,
                                            const llvm::Instruction* inst) {
    // 检查是否是堆内存
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(region);
    if (!symbolic_region) {
        return CheckerResult::Success();
    }
    if (symbolic_region->isFreed()) {
        return CheckerResult::Error("Use after free", inst);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkDoubleFree(const MemoryRegionPtr& region,
                                          const llvm::Instruction* inst) {
    // 检查是否是堆内存
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(region);
    if (!symbolic_region) {
        return CheckerResult::Error("Invalid Free", inst);
    }
    if (symbolic_region->isFreed()) {
        return CheckerResult::Error("Double free", inst);
    }
    return CheckerResult::Success();
}

// 检查堆溢出
/*
    region有两种情况
    1. Var/Symbolic Region 这种情况只需要考虑accessSize,size的大小
    2. Element Region 这种情况需要考虑accessSize,size以及offset的大小
*/

CheckerResult PtrChecker::recursiveCheckHeapOverflow(
    const MemoryRegionPtr& region, const llvm::Instruction* inst,
    const SymExprPtr& accessSize, SymExprPtr cumulativeOffset) {

    // 初始化累积偏移量
    if (!cumulativeOffset) {
        cumulativeOffset = state_.createConst(0);
    }
    // 递归检查每一层是否越界,即 当前层(size) < cumulativeOffset + accessSize && cumulativeOffset + accessSize > 0
    // LOG_WARN << "Check heap overflow: " << region->getKindString()
    //          << " cumulativeOffset: " << cumulativeOffset->toString()
    //          << " accessSize: " << accessSize->toString();

    auto off_add_access = state_.createBinary(cumulativeOffset, accessSize,
                                              BinarySymExpr::Op::Add);
    auto size = region->size;

    // 是否可能溢出
    auto size_check =
        state_.createCompare(off_add_access, size, CompareSymExpr::Op::Gt);
    if (state_.isFeasible(size_check)) {
        return CheckerResult::Error("Heap overflow", inst);
    }
    // 是否可能小于0
    auto down_check = state_.createCompare(
        off_add_access, state_.createConst(0), CompareSymExpr::Op::Lt);
    if (state_.isFeasible(down_check)) {
        return CheckerResult::Error("Index is less than zero ", inst);
    }
    // 然后如果是ElementRegion,叠加偏移量cumulativeOffset += offset,递归检查base

    if (region->getKind() == MemoryRegion::Kind::Element) {
        auto element_region = std::static_pointer_cast<ElementRegion>(region);
        auto offset = element_region->offset;
        auto new_cumulative_offset = state_.createBinary(
            cumulativeOffset, offset, BinarySymExpr::Op::Add);
        auto base = element_region->base;
        return recursiveCheckHeapOverflow(base, inst, accessSize,
                                          new_cumulative_offset);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkHeapOverflow(const MemoryRegionPtr& region,
                                            const llvm::Instruction* inst,
                                            const SymExprPtr& accessSize) {
    // 使用递归检查所有嵌套的ElementRegion
    return recursiveCheckHeapOverflow(region, inst, accessSize);
}
