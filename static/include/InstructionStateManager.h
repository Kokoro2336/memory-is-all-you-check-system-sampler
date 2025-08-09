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
#include <map>
#include <optional>
#include <unordered_map>
#include "InstructionState.h"
#include "Log.h"
#include "WorkItemState.h"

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
    size_t getCallStackId(const CallStack_t& stack) {
        // 如果调用栈为空，返回一个特殊ID，比如0
        if (stack.empty()) {
            return 0;
        }
        // 检查该调用栈是否已经存在
        auto it = callStackToIdMap_.find(stack);
        if (it != callStackToIdMap_.end()) {
            return it->second;
        }
        // 如果不存在，则添加新的调用栈
        size_t new_id = callStacks_.size();
        callStacks_.push_back(stack);
        callStackToIdMap_[stack] = new_id;
        return new_id;
    }

    // 新增：根据ID获取调用栈
    const CallStack_t& getCallStackById(size_t id) const {
        if (id >= callStacks_.size()) {
            // 返回一个静态的空vector以避免越界
            static const std::vector<CallFrame> EMPTYSTACK;
            return EMPTYSTACK;
        }
        return callStacks_[id];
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
    std::vector<std::vector<CallFrame>> callStacks_ = {{}};  // ID 0 永远是空栈
    std::map<std::vector<CallFrame>, size_t> callStackToIdMap_;
};

#define RecordEXE(inst) \
    InstructionStateManager::getInstance().recordInstructionExecution(inst)
#define RecordResult(inst, result) \
    InstructionStateManager::getInstance().recordInstructionResult(inst, result)
#define getCallStackId(stack) \
    InstructionStateManager::getInstance().getCallStackId(stack)
