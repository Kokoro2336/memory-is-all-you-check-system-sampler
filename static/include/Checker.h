#pragma once

#include <llvm/IR/Instruction.h>
#include <string>
#include "SymExpr.h"
#include "def.h"

class ProgramState;
enum class CheckerStatus {
    Success,
    Warning,
    Error,
};

struct CheckerResult {
    CheckerStatus status;
    std::string message;                   // 错误信息
    const llvm::Instruction* instruction;  // 出错的指令

    CheckerResult(CheckerStatus status, std::string message,
                  const llvm::Instruction* instruction)
        : status(status),
          message(std::move(message)),
          instruction(instruction) {}
    static CheckerResult Success() {
        return CheckerResult(CheckerStatus::Success, "", nullptr);
    }
    static CheckerResult Warning(std::string message,
                                 const llvm::Instruction* instruction) {
        return CheckerResult(CheckerStatus::Warning, std::move(message),
                             instruction);
    }
    static CheckerResult Error(std::string message,
                               const llvm::Instruction* instruction) {
        return CheckerResult(CheckerStatus::Error, std::move(message),
                             instruction);
    }

    void report() const;
};

using CheckFlag = uint32_t;
constexpr CheckFlag UseAfterFreeFlag = 1 << 0;
constexpr CheckFlag DoubleFreeFlag = 1 << 1;
constexpr CheckFlag HeapOverflowFlag = 1 << 2;
constexpr CheckFlag AllFlags =
    UseAfterFreeFlag | DoubleFreeFlag | HeapOverflowFlag;
constexpr CheckFlag NoCheckFlag = 0;
constexpr CheckFlag LoadFlag = UseAfterFreeFlag | HeapOverflowFlag;
constexpr CheckFlag StoreFlag = LoadFlag;
constexpr CheckFlag FreeFlag = DoubleFreeFlag;
constexpr CheckFlag BaseFlag = 0;
class PtrChecker {
   public:
    explicit PtrChecker(ProgramState& state) : state_(state) {}

    // 主检查接口 - 根据传入的检查标志执行相应检查
    bool checkPointer(const SymExprPtr& ptr, CheckFlag flags,
                      const llvm::Instruction* inst,
                      const SymExprPtr& accessSize = nullptr);

    // 针对具体指令类型的便捷检查方法
    bool checkLoadPtr(const SymExprPtr& ptr, const llvm::Instruction* inst,
                      const SymExprPtr& accessSize = nullptr) {
        return checkPointer(ptr, LoadFlag, inst, accessSize);
    }

    bool checkStorePtr(const SymExprPtr& ptr, const llvm::Instruction* inst,
                       const SymExprPtr& accessSize = nullptr) {
        return checkPointer(ptr, StoreFlag, inst, accessSize);
    }

    bool checkFreePtr(const SymExprPtr& ptr, const llvm::Instruction* inst,
                      const SymExprPtr& accessSize = nullptr) {
        return checkPointer(ptr, FreeFlag, inst, accessSize);
    }

   private:
    ProgramState& state_;

    // 各类具体检查方法
    static CheckerResult checkNull(const SymExprPtr& ptr,
                                   const llvm::Instruction* inst);

    static CheckerResult checkIsPtr(const SymExprPtr& ptr,
                                    const llvm::Instruction* inst);

    static CheckerResult checkUseAfterFree(const MemoryRegionPtr& region,
                                           const llvm::Instruction* inst);

    static CheckerResult checkDoubleFree(const MemoryRegionPtr& region,
                                         const llvm::Instruction* inst);

    static CheckerResult checkInvalidFree(const MemoryRegionPtr& region,
                                          const llvm::Instruction* inst);

    CheckerResult checkHeapOverflow(const MemoryRegionPtr& region,
                                    const llvm::Instruction* inst,
                                    const SymExprPtr& accessSize);

    CheckerResult recursiveCheckHeapOverflow(
        const MemoryRegionPtr& region, const llvm::Instruction* inst,
        const SymExprPtr& accessSize, SymExprPtr cumulativeOffset = nullptr);
};