/**
 * @file InstructionStateManager.h
 * @brief 
 * InstructionStateManager类用于管理LLVM IR指令的执行状态和结果记录。
 * 
 * 主要功能包括：
 * - 记录指令的执行次数和结果。
 * - 提供对特定指令状态的查询接口。
 */

#pragma once

#include <llvm/IR/Instruction.h>
#include <optional>
#include <unordered_map>
#include "InstructionState.h"
#include "Log.h"

class InstructionStateManager {
   public:
    static InstructionStateManager& getInstance() {
        static InstructionStateManager instance;
        return instance;
    }

    InstructionStateManager(const InstructionStateManager&) = delete;
    InstructionStateManager& operator=(const InstructionStateManager&) = delete;

    void recordInstructionExecution(const llvm::Instruction* inst) {
        if (!inst)
            return;

        InstructionState& state = getOrCreateInstructionState(inst);
        state.recordExecution();
    }

    void recordInstructionResult(const llvm::Instruction* inst,
                                 const CheckerResult& result) {
        if (!inst)
            return;

        InstructionState& state = getOrCreateInstructionState(inst);
        // 打印一下(调试)
        CLOG_ERROR("{} : {}", result.toString(),
                   getInstructionWithDebugInfo(inst));
        state.recordResult(result);
    }

    void resetStates() { instructionStates_.clear(); }

    std::optional<InstructionState*> getInstructionState(
        const llvm::Instruction* inst) {
        auto it = instructionStates_.find(inst);
        if (it == instructionStates_.end()) {
            return std::nullopt;
        }
        return &it->second;
    }

   private:
    InstructionStateManager() = default;
    ~InstructionStateManager() = default;

    InstructionState& getOrCreateInstructionState(
        const llvm::Instruction* inst) {
        auto it = instructionStates_.find(inst);
        if (it == instructionStates_.end()) {
            it = instructionStates_.emplace(inst, InstructionState(inst)).first;
        }
        return it->second;
    }

    std::unordered_map<const llvm::Instruction*, InstructionState>
        instructionStates_;
};

#define RecordEXE(inst) \
    InstructionStateManager::getInstance().recordInstructionExecution(inst)
#define RecordResult(inst, result) \
    InstructionStateManager::getInstance().recordInstructionResult(inst, result)
