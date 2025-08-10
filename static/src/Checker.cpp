#include "Checker.h"
#include <memory>
#include "CheckResult.h"
#include "InstructionStateManager.h"
#include "Log.h"
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "Solver.h"
#include "SymExpr.h"
#include "SymExprManager.h"
#include "config.h"
#include "utils.h"

namespace {}

bool PtrChecker::checkPointer(ProgramState& state, Solver& solver,
                              const SymExprPtr& symptr, CheckFlag flags,
                              const llvm::Instruction* inst,
                              const CallStack_t& currentCallStack,
                              const SymExprPtr& accessSize) {
    // 检查是不是指针
    size_t stack_id = getCallStackId(currentCallStack);
    if (!symptr || !symptr->is<LocSymExpr>()) {
        LOG_ERROR("Pointer expression is not a LocSymExpr: {}",
                  getInstructionWithDebugInfo(inst));
        RecordResult(inst,
                     CheckerResult::GenError(Error::NotPointerType, stack_id));
        return false;
    }
    LocSymExprPtr ptr = std::static_pointer_cast<LocSymExpr>(symptr);
    // 检查空指针
    auto result = checkNullPtr(ptr);
    result.callStackID = stack_id;
    if (result.status != CheckerStatus::Success) {
        if (flags & DoubleFreeFlag) {
            // Free NULL 是安全的，直接返回正确即可
            return true;
        }
        RecordResult(inst, result);
        if (result.status == CheckerStatus::Error)
            return false;  // 立即返回
    }

    auto region = ptr->getRegion();

    if (flags & UseAfterFreeFlag) {
        auto result = checkUseAfterFree(state, region);
        result.callStackID = stack_id;
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & DoubleFreeFlag) {
        auto result = checkFree(state, region);
        result.callStackID = stack_id;
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    if (flags & HeapOverflowFlag) {
        auto result = recursiveCheckHeapOverflow(solver, region, accessSize);
        result.callStackID = stack_id;
        if (result.status != CheckerStatus::Success) {
            RecordResult(inst, result);
        }
        if (result.status == CheckerStatus::Error) {
            return false;
        }
    }

    return true;
}

CheckerResult PtrChecker::checkUseAfterFree(ProgramState& state,
                                            const MemoryRegionPtr& region) {
    // 检查是否是堆内存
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

CheckerResult PtrChecker::checkNullPtr(const LocSymExprPtr& locExpr) {
    switch (locExpr->getState()) {
        [[likely]] case LocSymExpr::State::CONFIRMED:
            return CheckerResult::GenSuccess();
        case LocSymExpr::State::UNBIND:
        case LocSymExpr::State::UNKNOWN:
            return CheckerResult::GenWarning(Error::NullPtrDereference);
        case LocSymExpr::State::ISNULL:
            return CheckerResult::GenError(Error::NullPtrDereference);
    }
    return CheckerResult::GenError(Error::NullPtrDereference);
}

// 检查堆溢出
/*
    region有两种情况
    1. Var/Symbolic Region 这种情况只需要考虑accessSize,size的大小
    2. Element Region 这种情况需要考虑accessSize,size以及offset的大小
*/

CheckerResult PtrChecker::recursiveCheckHeapOverflow(
    Solver& solver, const MemoryRegionPtr& region, const SymExprPtr& accessSize,
    SymExprPtr cumulativeOffset) {

    // 初始化累积偏移量
    if (!cumulativeOffset) {
        cumulativeOffset = createConst(0);
    }

    auto off_add_access =
        createBinary(cumulativeOffset, accessSize, BinarySymExpr::Op::Add);
    auto size = region->size;

    // 是否可能溢出
    auto size_check =
        createCompare(off_add_access, size, CompareSymExpr::Op::Gt);
    if (solver.checkFeasible(size_check)) {
        LOG_INFO("Probally check heap overflow:{}", size_check->toString());
        if (!CONFIG.program_config.treat_warnings_as_errors &&
            size_check->isUnknown()) {
            // 如果size是未知的(也即是可能会发生溢出)，则返回警告
            return CheckerResult::GenWarning(Error::HeapOverflow);
        }
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    // 是否可能小于0
    auto down_check =
        createCompare(off_add_access, createConst(0), CompareSymExpr::Op::Le);
    if (solver.checkFeasible(down_check)) {
        LOG_ERROR("Detect heap downflow: {}", down_check->toString());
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
        auto new_cumulative_offset =
            createBinary(cumulativeOffset, offset, BinarySymExpr::Op::Add);
        auto base = element_region->base;
        return recursiveCheckHeapOverflow(solver, base, accessSize,
                                          new_cumulative_offset);
    }
    return CheckerResult::GenSuccess();
}

bool PtrChecker::checkMemcpyWithOnePtr(ProgramState& state, Solver& solver,
                                       const SymExprPtr& ptr,
                                       const llvm::Instruction* inst,
                                       const CallStack_t& stack,
                                       const SymExprPtr& accessSize) {
    if (!checkPointer(state, solver, ptr, UseAfterFreeFlag, inst, stack)) {
        return false;  // 如果源指针检查失败，直接返回
    }
    // memcpy如果检测数组溢出应该只需要检查相对最原始指针的偏移
    // 如果检测结构体溢出则需要检测每一级的偏移

    auto result = checkBaseRegionHeapOverflow(
        solver, std::static_pointer_cast<LocSymExpr>(ptr)->getRegion(),
        accessSize);

    if (result.status != CheckerStatus::Success) {
        size_t id = getCallStackId(stack);
        result.callStackID = id;
        RecordResult(inst, result);
    }
    if (result.status == CheckerStatus::Error) {
        return false;
    }

    return true;
}

// 只检查子区域到最原始的父区域的溢出(用于memcpy等操作)
CheckerResult PtrChecker::checkBaseRegionHeapOverflow(
    Solver& solver, const MemoryRegionPtr& region,
    const SymExprPtr& accessSize) {
    auto base_loc = region;
    auto cumulative_offset = createConst(0);
    while (base_loc->getKind() == MemoryRegion::Kind::Element) {
        auto element_region = std::static_pointer_cast<ElementRegion>(base_loc);
        if (element_region->base->getElementKind() ==
            ElementRegion::ElementKind::StructElement) {
            // 如果是结构体元素，需要检测偏移量相对结构体是否溢出，因为可能会覆盖其他字段，这一般都是错误
            // 反正，如果是数组元素，则只需要检测偏移量相对数组的大小是否溢出，不需要考虑字段的溢出，因为覆盖是允许的
            auto off_add_access = createBinary(cumulative_offset, accessSize,
                                               BinarySymExpr::Op::Add);
            auto size_check = createCompare(
                off_add_access, element_region->size, CompareSymExpr::Op::Gt);
            LOG_INFO("Check struct element heap overflow:{}",
                     size_check->toString());
            if (solver.checkFeasible(size_check)) {
                LOG_ERROR("Detect struct element overflow: {}",
                          size_check->toString());
                if (!CONFIG.program_config.treat_warnings_as_errors &&
                    size_check->isUnknown()) {
                    return CheckerResult::GenWarning(Error::HeapOverflow);
                }
                return CheckerResult::GenError(Error::HeapOverflow);
            }
        }
        cumulative_offset = createBinary(
            cumulative_offset,
            std::static_pointer_cast<ElementRegion>(base_loc)->offset,
            BinarySymExpr::Op::Add);

        base_loc = element_region->base;
    }
    auto off_add_access =
        createBinary(cumulative_offset, accessSize, BinarySymExpr::Op::Add);
    auto size_check =
        createCompare(off_add_access, base_loc->size, CompareSymExpr::Op::Gt);
    LOG_INFO("Check base region heap overflow:{}", size_check->toString());
    if (solver.checkFeasible(size_check)) {
        if (!CONFIG.program_config.treat_warnings_as_errors &&
            size_check->isUnknown()) {
            return CheckerResult::GenWarning(Error::HeapOverflow);
        }
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    return CheckerResult::GenSuccess();
}

bool PtrChecker::checkMemoryLeak(ProgramState& state,
                                 const CallStack_t& stack) {
    // 检查内存泄漏
    bool has_leak = false;
    size_t id = getCallStackId(stack);
    for (const auto& region : state.getMallocedRegions()) {
        auto symbolic_region =
            std::dynamic_pointer_cast<SymbolicRegion>(region);
        if (!symbolic_region) {
            LOG_ERROR(
                "Memory leak check failed: region is not a SymbolicRegion");
            continue;  // 如果不是SymbolicRegion，跳过检查
        }
        // 如果分配的内存没有标记为释放或者逃逸
        if (!state.checkFreed(symbolic_region) &&
            !state.checkEscaped(symbolic_region)) {
            // 如果没有被释放，记录内存泄漏
            auto result = CheckerResult::GenWarning(Error::MemoryLeak);
            result.callStackID = id;
            RecordResult(symbolic_region->allocInst,
                         result);  // 传入nullptr表示没有特定指令
            LOG_WARN("Memory leak detected: {}", symbolic_region->toString());
            has_leak = true;  // 标记有内存泄漏
        }
    }
    return has_leak;  // 返回true表示没有内存泄漏
}

bool PtrChecker::checkMemoryLeakForMain(ProgramState& state,
                                        const CallStack_t& stack) {
    // 从main函数中退出，不在乎是不是逸出的内存，只要没有free就报错
    // 检查内存泄漏
    bool has_leak = false;
    size_t id = getCallStackId(stack);
    for (const auto& region : state.getMallocedRegions()) {
        auto symbolic_region =
            std::dynamic_pointer_cast<SymbolicRegion>(region);
        if (!symbolic_region) {
            LOG_ERROR(
                "Memory leak check failed: region is not a SymbolicRegion");
            continue;  // 如果不是SymbolicRegion，跳过检查
        }
        // 如果分配的内存没有标记为释放
        if (!state.checkFreed(symbolic_region)) {
            // 如果没有被释放，记录内存泄漏
            auto result = CheckerResult::GenWarning(Error::MemoryLeak);
            result.callStackID = id;
            RecordResult(symbolic_region->allocInst,
                         result);  // 传入nullptr表示没有特定指令
            LOG_WARN("Memory leak detected: {}", symbolic_region->toString());
            has_leak = true;  // 标记有内存泄漏
        }
    }
    return has_leak;  // 返回true表示没有内存泄漏
}