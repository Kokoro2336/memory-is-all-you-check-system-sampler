#include "Checker.h"
#include <memory>
#include "CheckResult.h"
#include "InstructionStateManager.h"
#include "Log.h"
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "config.h"

namespace {}

bool PtrChecker::checkPointer(ProgramState& state, const SymExprPtr& ptr,
                              CheckFlag flags, const llvm::Instruction* inst,
                              const SymExprPtr& accessSize) {
    // 必须检查致命错误（会导致程序崩溃

    auto result = checkNull(ptr);
    if (result.status != CheckerStatus::Success) {
        RecordResult(inst, result);
        return false;  // 立即返回
    }

    result = checkIsPtr(ptr);
    if (result.status != CheckerStatus::Success) {
        RecordResult(inst, result);
        return false;
    }

    result = checkNullPtr(ptr);
    if (result.status != CheckerStatus::Success) {
        RecordResult(inst, result);
        return false;  // 立即返回
    }

    auto region = std::static_pointer_cast<LocSymExpr>(ptr)->getRegion();

    if (flags & UseAfterFreeFlag) {
        auto result = checkUseAfterFree(state, region);
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & DoubleFreeFlag) {
        auto result = checkFree(state, region);
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & HeapOverflowFlag) {
        auto result = recursiveCheckHeapOverflow(state, region, accessSize);
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    return true;
}

// 各类具体检查方法
CheckerResult PtrChecker::checkNull(const SymExprPtr& ptr) {
    if (!ptr) {
        return CheckerResult::GenError(Error::NullPtr);
    }
    // TODO(qiuy) Check if the ptr is zero
    return CheckerResult::GenSuccess();
}

CheckerResult PtrChecker::checkIsPtr(const SymExprPtr& ptr) {
    if (ptr->getKind() != SymExpr::Kind::Loc) {
        return CheckerResult::GenError(Error::NotAPointerType);
    }
    return CheckerResult::GenSuccess();
}

CheckerResult PtrChecker::checkUseAfterFree(ProgramState& state,
                                            const MemoryRegionPtr& region) {
    // 检查是否是堆内存
    // auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(region);
    // if (!symbolic_region) {
    //     return CheckerResult::GenSuccess();
    // }
    auto base_region = region;
    while (base_region) {
        if (state.checkFreed(base_region)) {
            return CheckerResult::GenError(Error::UseAfterFree);
        }
        // 如果是ElementRegion,继续检查父区域
        if (base_region->getKind() == MemoryRegion::Kind::Element) {
            auto element_region =
                std::static_pointer_cast<ElementRegion>(base_region);
            base_region = element_region->base;
        } else {
            // 如果不是ElementRegion,则直接返回
            break;
        }
    }
    // if (state.checkFreed(symbolic_region)) {
    //     return CheckerResult::GenError(Error::UseAfterFree);
    // }
    return CheckerResult::GenSuccess();
}

CheckerResult PtrChecker::checkFree(ProgramState& state,
                                    const MemoryRegionPtr& region) {
    // 检查是否是堆内存
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(region);
    if (!symbolic_region) {
        return CheckerResult::GenError(Error::InvalidFree);
    }
    if (state.checkFreed(symbolic_region)) {
        return CheckerResult::GenError(Error::DoubleFree);
    }
    return CheckerResult::GenSuccess();
}

CheckerResult PtrChecker::checkNullPtr(const SymExprPtr& locExpr) {
    // 检查是否是指针类型
    if (locExpr->getKind() != SymExpr::Kind::Loc) {
        return CheckerResult::GenError(Error::NotAPointerType);
    }
    // 检查是否是空指针
    auto loc = std::static_pointer_cast<LocSymExpr>(locExpr);
    if (loc->isNull()) {
        return CheckerResult::GenError(Error::NullPtrDereference);
    }
    return CheckerResult::GenSuccess();
}

// 检查堆溢出
/*
    region有两种情况
    1. Var/Symbolic Region 这种情况只需要考虑accessSize,size的大小
    2. Element Region 这种情况需要考虑accessSize,size以及offset的大小
*/

CheckerResult PtrChecker::recursiveCheckHeapOverflow(
    ProgramState& state, const MemoryRegionPtr& region,
    const SymExprPtr& accessSize, SymExprPtr cumulativeOffset) {

    // 初始化累积偏移量
    if (!cumulativeOffset) {
        cumulativeOffset = ProgramState::createConst(0);
    }

    auto off_add_access = ProgramState::createBinary(
        cumulativeOffset, accessSize, BinarySymExpr::Op::Add);
    auto size = region->size;

    // 是否可能溢出
    auto size_check = ProgramState::createCompare(off_add_access, size,
                                                  CompareSymExpr::Op::Gt);
    if (state.isFeasible(size_check)) {
        if (!CONFIG.program_config.treat_warnings_as_errors &&
            size_check->isUnknown()) {
            // 如果size是未知的(也即是可能会发生溢出)，则返回警告
            return CheckerResult::GenWarning(Error::HeapOverflow);
        }
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    // 是否可能小于0
    auto down_check = ProgramState::createCompare(
        off_add_access, ProgramState::createConst(0), CompareSymExpr::Op::Lt);
    if (state.isFeasible(down_check)) {
        if (!CONFIG.program_config.treat_warnings_as_errors &&
            down_check->isUnknown()) {
            // 如果size是未知的(也即是可能会发生溢出)，则返回警告
            return CheckerResult::GenWarning(Error::HeapOverflow);
        }
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    // 然后如果是ElementRegion,叠加偏移量cumulativeOffset += offset,递归检查base

    if (region->getKind() == MemoryRegion::Kind::Element) {
        auto element_region = std::static_pointer_cast<ElementRegion>(region);
        auto offset = element_region->offset;
        auto new_cumulative_offset = ProgramState::createBinary(
            cumulativeOffset, offset, BinarySymExpr::Op::Add);
        auto base = element_region->base;
        return recursiveCheckHeapOverflow(state, base, accessSize,
                                          new_cumulative_offset);
    }
    return CheckerResult::GenSuccess();
}

bool PtrChecker::checkMemcpy(ProgramState& state, const SymExprPtr& dest,
                             const SymExprPtr& src,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize) {
    if (!checkPointer(state, dest, UseAfterFreeFlag, inst)) {
        return false;  // 如果目标指针检查失败，直接返回
    }
    if (!checkPointer(state, src, UseAfterFreeFlag, inst)) {
        return false;  // 如果源指针检查失败，直接返回
    }
    // memcpy检测溢出应该只需要检查相对最原始指针的偏移
    auto result = checkBaseRegionHeapOverflow(
        state, std::static_pointer_cast<LocSymExpr>(dest)->getRegion(),
        accessSize);
    if (result.status != CheckerStatus::Success) {
        RecordResult(inst, result);
    }
    if (result.status == CheckerStatus::Error) {
        return false;
    }

    result = checkBaseRegionHeapOverflow(
        state, std::static_pointer_cast<LocSymExpr>(src)->getRegion(),
        accessSize);
    if (result.status != CheckerStatus::Success) {
        RecordResult(inst, result);
    }
    if (result.status == CheckerStatus::Error) {
        return false;
    }

    return true;
}

// 只检查子区域到最原始的父区域的溢出(用于memcpy等操作)
CheckerResult PtrChecker::checkBaseRegionHeapOverflow(
    ProgramState& state, const MemoryRegionPtr& region,
    const SymExprPtr& accessSize) {
    auto base_loc = region;
    auto cumulative_offset = ProgramState::createConst(0);
    while (base_loc->getKind() == MemoryRegion::Kind::Element) {
        cumulative_offset = ProgramState::createBinary(
            cumulative_offset,
            std::static_pointer_cast<ElementRegion>(base_loc)->offset,
            BinarySymExpr::Op::Add);
        auto element_region = std::static_pointer_cast<ElementRegion>(base_loc);
        base_loc = element_region->base;
    }
    auto off_add_access = ProgramState::createBinary(
        cumulative_offset, accessSize, BinarySymExpr::Op::Add);
    auto size_check = ProgramState::createCompare(
        off_add_access, base_loc->size, CompareSymExpr::Op::Gt);
    LOG_INFO("Check base region heap overflow:{}", size_check->toString());
    if (state.isFeasible(size_check)) {
        if (!CONFIG.program_config.treat_warnings_as_errors &&
            size_check->isUnknown()) {
            // 如果size是未知的(也即是可能会发生溢出)，则返回警告
            return CheckerResult::GenWarning(Error::HeapOverflow);
        }
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    return CheckerResult::GenSuccess();
}