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

    // Deleted copy constructor and assignment operator to prevent copies
    InstructionStateManager(const InstructionStateManager&) = delete;
    InstructionStateManager& operator=(const InstructionStateManager&) = delete;

    // Records that an instruction has been executed
    void recordInstructionExecution(const llvm::Instruction* inst) {
        if (!inst)
            return;

        // std::lock_guard<std::mutex> lock(mutex_);
        InstructionState& state = getOrCreateInstructionState(inst);
        state.recordExecution();
    }

    // Records a checker result (error or warning) for an instruction
    void recordInstructionResult(const llvm::Instruction* inst,
                                 const CheckerResult& result) {
        if (!inst)
            return;

        // std::lock_guard<std::mutex> lock(mutex_);
        InstructionState& state = getOrCreateInstructionState(inst);
        // 打印一下(调试)
        CLOG_ERROR("{} : {}", result.toString(),
                   getInstructionWithDebugInfo(inst));
        state.recordResult(result);
    }

    // Clears all recorded states (e.g., for a new analysis run)
    void resetStates() {
        // std::lock_guard<std::mutex> lock(mutex_);
        instructionStates_.clear();
    }

    std::optional<InstructionState*> getInstructionState(
        const llvm::Instruction* inst) {
        auto it = instructionStates_.find(inst);
        if (it == instructionStates_.end()) {
            return std::nullopt;
        }
        return &it->second;
    }

   private:
    // Private constructor for singleton
    InstructionStateManager() = default;
    // Private destructor (optional, as it's a global singleton)
    ~InstructionStateManager() = default;

    // Internal helper to get or create InstructionState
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
    // mutable std::mutex
    //     mutex_;  // mutable to allow locking in const printSummary
};

#define RecordEXE(inst) \
    InstructionStateManager::getInstance().recordInstructionExecution(inst)
#define RecordResult(inst, result) \
    InstructionStateManager::getInstance().recordInstructionResult(inst, result)
