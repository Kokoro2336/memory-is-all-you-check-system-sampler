/**
 * @brief
 * PtrChecker类用于对LLVM IR中的指针操作进行内存安全静态分析。
 *
 * 主要功能包括：
 * - 检查指针的使用情况，包括加载、存储和释放操作。
 * - 检测内存泄漏、使用后释放、双重释放和堆溢出等常见内存错误。
 * - 提供便捷的检查方法，支持对特定指令类型的指针操作进行分析。
 * - 支持对内存区域的递归堆溢出检查。
 */

#pragma once

#include <llvm/IR/Instruction.h>
#include <memory>
#include "CheckResult.h"
#include "Solver.h"
#include "SymExpr.h"
#include "WorkItemState.h"

class ProgramState;

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

using CheckFlag = uint32_t;
constexpr CheckFlag BaseFlag = 0;
constexpr CheckFlag UseAfterFreeFlag = 1 << 1;
constexpr CheckFlag DoubleFreeFlag = 1 << 2;
constexpr CheckFlag HeapOverflowFlag = 1 << 3;

constexpr CheckFlag LoadFlag = UseAfterFreeFlag | HeapOverflowFlag;
constexpr CheckFlag StoreFlag = UseAfterFreeFlag | HeapOverflowFlag;
constexpr CheckFlag FreeFlag = DoubleFreeFlag;

class PtrChecker {
   public:
    PtrChecker() = delete;
    ~PtrChecker() = delete;
    PtrChecker(const PtrChecker&) = delete;
    PtrChecker& operator=(const PtrChecker&) = delete;

    // 主检查接口 - 根据传入的检查标志执行相应检查
    static bool checkPointer(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr, CheckFlag flags,
                             const llvm::Instruction* inst,
                             const CallStack_t& currentCallStack,
                             const SymExprPtr& accessSize = nullptr);

    // 内存泄漏检测接口
    static bool checkMemoryLeak(ProgramState& state, const CallStack_t& stack);
    static bool checkMemoryLeakForMain(ProgramState& state,
                                       const CallStack_t& stack);

    // 针对具体指令类型的便捷检查方法
    static bool checkLoadPtr(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const CallStack_t& currentCallStack,

                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, LoadFlag, inst,
                            currentCallStack, accessSize);
    }

    static bool checkStorePtr(ProgramState& state, Solver& solver,
                              const SymExprPtr& ptr,
                              const llvm::Instruction* inst,
                              const CallStack_t& currentCallStack,
                              const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, StoreFlag, inst,
                            currentCallStack, accessSize);
    }

    static bool checkFreePtr(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const CallStack_t& currentCallStack,
                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, FreeFlag, inst,
                            currentCallStack, accessSize);
    }

    // 检查memcpy的特殊检测器
    static bool checkMemcpy(ProgramState& state, Solver& solver,
                            const SymExprPtr& dest, const SymExprPtr& src,
                            const llvm::Instruction* inst,
                            const CallStack_t& currentCallStack,
                            const SymExprPtr& accessSize = nullptr) {
        return (checkMemcpyWithOnePtr(state, solver, dest, inst,
                                      currentCallStack, accessSize) &&
                checkMemcpyWithOnePtr(state, solver, src, inst,
                                      currentCallStack, accessSize));
    }

    static bool checkMemcpyWithOnePtr(ProgramState& state, Solver& solver,
                                      const SymExprPtr& ptr,
                                      const llvm::Instruction* inst,
                                      const CallStack_t& currentCallStack,
                                      const SymExprPtr& accessSize = nullptr);

    // 各类具体检查方法
    static CheckerResult checkUseAfterFree(ProgramState& state,
                                           const MemoryRegionPtr& region);

    static CheckerResult checkFree(ProgramState& state,
                                   const MemoryRegionPtr& region);

    static CheckerResult checkNullPtr(const LocSymExprPtr& locExpr);

    static CheckerResult recursiveCheckHeapOverflow(
        Solver& solver, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize, SymExprPtr cumulativeOffset = nullptr);
    static CheckerResult checkBaseRegionHeapOverflow(
        Solver& solver, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize);
};