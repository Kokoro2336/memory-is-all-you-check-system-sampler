#pragma once

#include <llvm/IR/Instruction.h>
#include <llvm/Support/raw_ostream.h>
#include <string>
#include <unordered_map>
#include "CheckResult.h"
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
    std::unordered_map<Error, unsigned int> errorCounts;
    // 统计每种警告类型的出现次数
    std::unordered_map<Error, unsigned int> warningCounts;

    explicit InstructionState(const llvm::Instruction* instruction)
        : inst(instruction) {
        if (inst) {
            instStr = getInstructionWithDebugInfo(inst);  // 假设这个函数存在
        } else {
            instStr = "Unknown Instruction";
        }
        // 可以在这里预初始化map，如果Error的范围是固定的
        // for (int i = 0; i < static_cast<int>(Error::MaxErrorType); ++i) {
        //    errorCounts[static_cast<Error>(i)] = 0;
        //    warningCounts[static_cast<Error>(i)] = 0;
        // }
    }

    // 记录一次执行
    void recordExecution() { executionCount++; }

    // 记录一个检查结果
    void recordResult(const CheckerResult& result) {
        if (result.status == CheckerStatus::Error) {
            errorCounts[result.error]++;

        } else if (result.status == CheckerStatus::Warning) {
            warningCounts[result.error]++;
        }
    }

    // 获取特定错误类型的总次数
    unsigned getTotalErrorCount() const {
        unsigned total = 0;
        for (const auto& pair : errorCounts) {
            total += pair.second;
        }
        return total;
    }

    // 获取特定警告类型的总次数
    unsigned getTotalWarningCount() const {
        unsigned total = 0;
        for (const auto& pair : warningCounts) {
            total += pair.second;
        }
        return total;
    }

    // 获取特定错误类型的次数
    unsigned getSpecificErrorCount(Error type) const {
        auto it = errorCounts.find(type);
        return (it != errorCounts.end()) ? it->second : 0;
    }

    // 获取特定警告类型的次数
    unsigned getSpecificWarningCount(Error type) const {
        auto it = warningCounts.find(type);
        return (it != warningCounts.end()) ? it->second : 0;
    }
};