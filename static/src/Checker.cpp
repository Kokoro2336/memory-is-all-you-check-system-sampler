#include "Checker.h"
#include <memory>
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "debug.h"
#include "utils.h"

namespace {

void reportAndAdd(ProgramState& state, CheckerResult& result) {
    // 这里可以添加日志记录或其他处理
    if (result.status == CheckerStatus::Error) {
        ERROR(result.message);
    } else if (result.status == CheckerStatus::Warning) {
        WARN(result.message);
    }
    state.addCheckerResult(std::move(result));
}  // namespace
}  // namespace
// 主检查接口 - 根据传入的检查标志执行相应检查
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
        auto result = CheckerResult::Error(
            "Not a valid memory region" + getInstructionWithDebugInfo(inst),
            inst);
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
        return CheckerResult::Error(
            "Null pointer dereference" + getInstructionWithDebugInfo(inst),
            inst);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkIsPtr(const SymExprPtr& ptr,
                                     const llvm::Instruction* inst) {
    if (ptr->getKind() != SymExpr::Kind::Loc) {
        return CheckerResult::Error(
            "Not a pointer type" + getInstructionWithDebugInfo(inst), inst);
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
        return CheckerResult::Error(
            "Use after free" + getInstructionWithDebugInfo(inst), inst);
    }
    return CheckerResult::Success();
}

CheckerResult PtrChecker::checkDoubleFree(const MemoryRegionPtr& region,
                                          const llvm::Instruction* inst) {
    // 检查是否是堆内存
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(region);
    if (!symbolic_region) {
        return CheckerResult::Error(
            "Invalid Free" + getInstructionWithDebugInfo(inst), inst);
    }
    if (symbolic_region->isFreed()) {
        return CheckerResult::Error(
            "Double free" + getInstructionWithDebugInfo(inst), inst);
    }
    return CheckerResult::Success();
}

// 检查堆溢出
/*
    region有两种情况
    1. Var/Symbolic Region 这种情况只需要考虑accessSize,size的大小
    2. Element Region 这种情况需要考虑accessSize,size以及offset的大小
*/
CheckerResult PtrChecker::checkHeapOverflow(const MemoryRegionPtr& region,
                                            const llvm::Instruction* inst,
                                            const SymExprPtr& accessSize) {

    switch (region->getKind()) {
        case MemoryRegion::Kind::Var:
        case MemoryRegion::Kind::Symbolic: {
            // 出界判断： size < accessSize
            auto bool_sym = state_.createCompare(region->size, accessSize,
                                                 CompareSymExpr::Op::Lt);
            if (state_.isFeasible(bool_sym)) {
                // 如果size是不确定的值，只输出警告，因为无法准确判断是否会溢出，只是可能移除
                if (region->size->unknown) {
                    return CheckerResult::Warning(
                        "Heap overflow" + getInstructionWithDebugInfo(inst),
                        inst);
                }
                return CheckerResult::Error(
                    "Heap overflow" + getInstructionWithDebugInfo(inst), inst);
            }
            break;
        }
        case MemoryRegion::Kind::Element: {
            // 出界判断： base(size) < accessSize + offset
            auto element_region =
                std::dynamic_pointer_cast<ElementRegion>(region);
            LOG("Element region size: " +
                element_region->base->size->toString());
            LOG("Element region offset: " + element_region->offset->toString());
            LOG("Element region access size: " + accessSize->toString());
            auto bool_sym = state_.createCompare(
                element_region->base->size,
                state_.createBinary(accessSize, element_region->offset,
                                    BinarySymExpr::Op::Add),
                CompareSymExpr::Op::Lt);
            if (state_.isFeasible(bool_sym)) {
                if (bool_sym->unknown) {
                    return CheckerResult::Warning(
                        "Heap overflow" + getInstructionWithDebugInfo(inst),
                        inst);
                }
                return CheckerResult::Error(
                    "Heap overflow" + getInstructionWithDebugInfo(inst), inst);
            }
            break;
        }
    }
    return CheckerResult::Success();
}