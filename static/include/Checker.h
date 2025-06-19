#pragma once

#include <llvm/IR/Instruction.h>
#include <memory>  // Required for std::shared_ptr
#include "CheckResult.h"
#include "SymExpr.h"  // Forward declarations for SymExprPtr

class ProgramState;

// Forward declaration for MemoryRegion (if not in SymExprFwd.h or ProgramStateFwd.h)
class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

using CheckFlag = uint32_t;
constexpr CheckFlag NullFlag = 1 << 0;
constexpr CheckFlag IsPtrFlag = 1 << 1;
constexpr CheckFlag UseAfterFreeFlag = 1 << 2;
constexpr CheckFlag DoubleFreeFlag = 1 << 3;
constexpr CheckFlag HeapOverflowFlag = 1 << 4;
constexpr CheckFlag NullPtrFlag = 1 << 5;

// Common flag combinations
constexpr CheckFlag LoadFlag =
    NullFlag | IsPtrFlag | UseAfterFreeFlag | HeapOverflowFlag | NullPtrFlag;
constexpr CheckFlag StoreFlag =
    NullFlag | IsPtrFlag | UseAfterFreeFlag | HeapOverflowFlag | NullPtrFlag;
constexpr CheckFlag FreeFlag =
    NullFlag | IsPtrFlag | DoubleFreeFlag | NullPtrFlag;
constexpr CheckFlag BaseFlag =
    IsPtrFlag;  // Minimal check: is the pointer expression itself valid?

class PtrChecker {
   public:
    // PtrChecker is now a utility class with static methods. Prevent instantiation.
    PtrChecker() = delete;
    ~PtrChecker() = delete;
    PtrChecker(const PtrChecker&) = delete;
    PtrChecker& operator=(const PtrChecker&) = delete;

    // 主检查接口 - 根据传入的检查标志执行相应检查
    static bool checkPointer(ProgramState& state, const SymExprPtr& ptr,
                             CheckFlag flags, const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr);

    // 针对具体指令类型的便捷检查方法
    static bool checkLoadPtr(ProgramState& state, const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, ptr, LoadFlag, inst, accessSize);
    }

    static bool checkStorePtr(ProgramState& state, const SymExprPtr& ptr,
                              const llvm::Instruction* inst,
                              const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, ptr, StoreFlag, inst, accessSize);
    }

    static bool checkFreePtr(ProgramState& state, const SymExprPtr& ptr,
                             const llvm::Instruction* inst,
                             const SymExprPtr& accessSize = nullptr) {
        return checkPointer(state, ptr, FreeFlag, inst, accessSize);
    }

    static bool checkMemcpy(ProgramState& state, const SymExprPtr& dest,
                            const SymExprPtr& src,
                            const llvm::Instruction* inst,
                            const SymExprPtr& accessSize = nullptr);

    // private: // Helper methods are also static. Can be in an anonymous namespace in .cpp if preferred.
    // 各类具体检查方法
    // Checks if the ptr is null
    static CheckerResult checkNull(const SymExprPtr& ptr);
    // Checks if the SymExprPtr is not SymExpr::Kind::Loc
    static CheckerResult checkIsPtr(const SymExprPtr& ptr);

    // static CheckerResult checkIsPtr(const SymExprPtr& ptr , const llvm::Instruction* inst);

    static CheckerResult checkUseAfterFree(ProgramState& state,
                                           const MemoryRegionPtr& region);

    static CheckerResult checkFree(ProgramState& state,
                                   const MemoryRegionPtr& region);

    static CheckerResult checkNullPtr(const SymExprPtr& locExpr);

    static CheckerResult recursiveCheckHeapOverflow(
        ProgramState& state, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize, SymExprPtr cumulativeOffset = nullptr);
    static CheckerResult checkBaseRegionHeapOverflow(
        ProgramState& state, const MemoryRegionPtr& region,
        const SymExprPtr& accessSize);
};