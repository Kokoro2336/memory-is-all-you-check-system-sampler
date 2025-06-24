#pragma once

#include <llvm/IR/Instruction.h>
#include <memory>  // Required for std::shared_ptr
#include "CheckResult.h"
#include "Solver.h"
#include "SymExpr.h"  // Forward declarations for SymExprPtr

class ProgramState;

// Forward declaration for MemoryRegion (if not in SymExprFwd.h or ProgramStateFwd.h)
class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

using CheckFlag = uint32_t;
constexpr CheckFlag BaseFlag = 0;
constexpr CheckFlag UseAfterFreeFlag = 1 << 1;
constexpr CheckFlag DoubleFreeFlag = 1 << 2;
constexpr CheckFlag HeapOverflowFlag = 1 << 3;

// Common flag combinations
constexpr CheckFlag LoadFlag = UseAfterFreeFlag | HeapOverflowFlag;
constexpr CheckFlag StoreFlag = UseAfterFreeFlag | HeapOverflowFlag;
constexpr CheckFlag FreeFlag = DoubleFreeFlag;

class PtrChecker {
   public:
    // PtrChecker is now a utility class with static methods. Prevent instantiation.
    PtrChecker() = delete;
    ~PtrChecker() = delete;
    PtrChecker(const PtrChecker&) = delete;
    PtrChecker& operator=(const PtrChecker&) = delete;

    // 主检查接口 - 根据传入的检查标志执行相应检查
    static bool checkPointer(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr, CheckFlag flags,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr);

    // 内存泄漏检测接口
    static bool checkMemoryLeak(ProgramState& state);

    // 针对具体指令类型的便捷检查方法
    static bool checkLoadPtr(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, LoadFlag, inst, accessSize);
    }

    static bool checkStorePtr(ProgramState& state, Solver& solver,
                              const SymExprPtr& ptr,
                              const llvm::Instruction* inst,
                              const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, StoreFlag, inst, accessSize);
    }

    static bool checkFreePtr(ProgramState& state, Solver& solver,
                             const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, solver, ptr, FreeFlag, inst, accessSize);
    }

    static bool checkMemcpy(ProgramState& state, Solver& solver,
                            const SymExprPtr& dest, const SymExprPtr& src,
                            const llvm::Instruction* inst,
                            const SymExprPtr& accessSize = nullptr) {
        return (checkMemcpyWithOnePtr(state, solver, dest, inst, accessSize) &&
                checkMemcpyWithOnePtr(state, solver, src, inst, accessSize));
    }

    static bool checkMemcpyWithOnePtr(ProgramState& state, Solver& solver,
                                      const SymExprPtr& ptr,
                                      const llvm::Instruction* inst,
                                      const SymExprPtr& accessSize = nullptr);

    // 各类具体检查方法
    static CheckerResult checkUseAfterFree(ProgramState& state,
                                           const MemoryRegionPtr& region);

    static CheckerResult checkFree(ProgramState& state,
                                   const MemoryRegionPtr& region);

    static CheckerResult checkNullPtr(const SymExprPtr& locExpr);

    static CheckerResult recursiveCheckHeapOverflow(
        Solver& solver, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize, SymExprPtr cumulativeOffset = nullptr);
    static CheckerResult checkBaseRegionHeapOverflow(
        Solver& solver, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize);
};