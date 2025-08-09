/**
 * @file InstructionState.h
 * @brief 
 * InstructionState类用于表示LLVM IR指令的状态，包括执行次数和错误统计。 
 */

#pragma once

#include <llvm/IR/Instruction.h>
#include <llvm/Support/raw_ostream.h>
#include <set>
#include <string>
#include "CheckResult.h"
#include "ErrorInstance.h"
#include "utils.h"

// 为 ErrorType 提供 std::hash 特化 (如果 ErrorType 是 enum class)
namespace std {
template <>
struct hash<Error> {
    std::size_t operator()(const Error& et) const {
        return std::hash<std::underlying_type_t<Error>>()(
            static_cast<std::underlying_type_t<Error>>(et));
    }
};
}  // namespace std

struct InstructionState {
    const llvm::Instruction* inst = nullptr;
    std::string instStr;
    unsigned executionCount = 0;
    // 统计每种错误类型的出现次数
    std::set<ErrorInstance> results;

    explicit InstructionState(const llvm::Instruction* instruction)
        : inst(instruction) {
        if (inst) {
            instStr = getInstructionWithDebugInfo(inst);  // 假设这个函数存在
        } else {
            instStr = "Unknown Instruction";
        }
    }

    // 记录一次执行
    void recordExecution() { executionCount++; }

    // 记录一个检查结果
    void recordResult(const CheckerResult& result) {
        // CheckerResult 现在需要包含 callStackId
        if (result.status == CheckerStatus::Error ||
            result.status == CheckerStatus::Warning) {
            // emplace 会直接用参数构造 ErrorInstance 并插入 set
            results.emplace(result.error, result.callStackID);
        }
    }

    // 提供对所有结果的访问
    const std::set<ErrorInstance>& getResults() const { return results; }
};