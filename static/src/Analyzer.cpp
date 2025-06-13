#include "Analyzer.h"
#include <llvm/IR/Constants.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Metadata.h>
#include <llvm/IR/Type.h>
#include <unordered_set>
#include "CheckResult.h"
#include "InstructionStateManager.h"

// 关注的错误
static std::unordered_set<Error> cares_errors = {
    Error::DoubleFree, Error::HeapOverflow, Error::UseAfterFree,
    Error::InvalidFree};

std::string Analyzer::generateInstructionReport(const llvm::Instruction* I) {
    // Check if the instruction is a memory instruction
    auto state_opt = StateManager.getInstructionState(I);
    if (state_opt.has_value()) {
        auto* state = state_opt.value();
        if (state->errorCounts.empty() && state->warningCounts.empty()) {
            // 如果这个指令是安全的，就不输出
            return "";
        }
        // Generate report for the memory instruction
        std::ostringstream oss;
        oss << "Instruction: " << getInstructionWithDebugInfo(I) << "\n";
        oss << "{" << "\n";
        oss << "\tExecution Count: " << state->executionCount << "\n";
        if (!state->errorCounts.empty()) {
            oss << "\tErrors:\n";
            for (const auto& [error, count] : state->errorCounts) {
                oss << "\t\t" << Error2String(error) << ": " << count
                    << " times\n";
            }
        }
        if (!state->warningCounts.empty()) {
            oss << "\tWarnings:\n";
            for (const auto& [warning, count] : state->warningCounts) {
                oss << "\t\t" << Error2String(warning) << ": " << count
                    << " times\n";
            }
        }
        oss << "}\n";
        return oss.str();
    }
    // 如果没有状态信息，说明这个指令不是内存相关的指令
    return "";
}

void Analyzer::generateFunctionReport(const llvm::Function* F) {
    std::vector<std::string> reports;
    for (const auto& bb : *F) {
        for (const auto& i : bb) {
            // Generate report for this instruction
            auto string = generateInstructionReport(&i);
            if (!string.empty()) {
                reports.push_back(string);
            }
        }
    }
    if (!reports.empty()) {
        // 输出函数名
        *out_ptr_ << "Function: " << F->getName().str() << "\n";
        *out_ptr_ << "----------------------------------------\n";
        // 输出所有指令的报告
        for (const auto& report : reports) {
            *out_ptr_ << report;
        }
        *out_ptr_ << "----------------------------------------\n";
    }
}

void Analyzer::addMetadataToInstruction(llvm::Instruction* i,
                                        llvm::LLVMContext& ctx) {
    auto state_opt = StateManager.getInstructionState(i);

    if (!state_opt.has_value()) {
        return;  // No state, no metadata based on this logic
    }

    const auto* state = state_opt.value();
    const auto& errors = state->errorCounts;
    const auto& warnings = state->warningCounts;
    // 只关心 cares_errors 中的错
    // 一般一条指令只会有一种错误/警告
    int total_errors = 0;
    for (const auto& [error, count] : errors) {
        if (cares_errors.count(error)) {
            total_errors += count;
        }
    }
    int total_warnings = 0;
    for (const auto& [warning, count] : warnings) {
        if (cares_errors.count(warning)) {
            total_warnings += count;
        }
    }
    int execution_times = state->executionCount;

    // --- 配置参数 (临时硬编码，后续可以作为 Analyzer 成员或配置传入) ---
    const double error_dangerous_threshold_ratio =
        0.2;  // 错误超过X则标记为Dangerous
    const int error_dubious_first_n_times =
        3;  // 如果错误存在但是不多吗，则启动前N次检测
    const double warning_dangerous_threshold_ratio =
        0.7;  // 警告占比非常高则标记为dangerous的阈值
    const double warning_dubious_first_n_min_ratio =
        0.2;  // 警告占比非常小则标记为前N次检测的阈值
    const int warning_dubious_first_n_times =
        2;  // 警告导致的前N次检测的N值 (例如1-2，这里取2)

    // --- 逻辑判断 ---
    MetadataType type = MetadataType::Safe;  // 默认安全
    int check_times = 0;
    int probal = 0;  // 1/N

    // 0. 无错误无警告 -> Safe
    if (total_errors == 0 && total_warnings == 0) {
        type = MetadataType::Safe;
    }
    // 1. 错误占比高 -> Dangerous
    else if (total_errors > 0 &&
             (static_cast<double>(total_errors) / execution_times) >
                 error_dangerous_threshold_ratio) {
        type = MetadataType::Dangerous;
    }
    // 2. 存在错误但占比不高 -> DubiousForFirstNTime
    else if (total_errors > 0) {
        type = MetadataType::DubiousForFirstNTime;
        check_times = error_dubious_first_n_times;
    }
    // 3. 无错误，但有警告
    else {
        double warning_ratio =
            static_cast<double>(total_warnings) / execution_times;
        // 3.1 警告占比非常高 -> Dangerous
        if (warning_ratio > warning_dangerous_threshold_ratio) {
            type = MetadataType::Dangerous;
        }
        // 3.2 警告占比非常小 -> DubiousForFirstNTime
        else if (warning_ratio < warning_dubious_first_n_min_ratio) {
            type = MetadataType::DubiousForFirstNTime;
            check_times = warning_dubious_first_n_times;
        }
        // 3.3 警告占比适中 -> DubiousForProbN
        else {
            type = MetadataType::DubiousForProbN;
            // 检测概率为 warning_ratio 的倒数，故N为 (int)(1/warning_ratio)且至少为2
            probal = static_cast<int>(1.0 / warning_ratio);
            if (probal < 2) {
                probal = 2;  // 至少为2
            }
        }
    }

    // --- 添加元数据 ---

    if (type == MetadataType::Safe) {
        // 如果是安全的，就不添加元数据
        return;
    }

    llvm::Type* int32_type = llvm::Type::getInt32Ty(ctx);
    llvm::Constant* safe_type_val_const =
        llvm::ConstantInt::get(int32_type, static_cast<int>(type));
    llvm::MDNode* safe_type_node = llvm::MDNode::get(
        ctx, llvm::ConstantAsMetadata::get(safe_type_val_const));
    i->setMetadata("miao.memAccess.safeType", safe_type_node);

    if (type == MetadataType::DubiousForProbN) {
        llvm::Constant* probal_const =
            llvm::ConstantInt::get(int32_type, probal);
        llvm::MDNode* probal_node =
            llvm::MDNode::get(ctx, llvm::ConstantAsMetadata::get(probal_const));
        i->setMetadata("miao.memAccess.checkProbability", probal_node);
    } else if (type == MetadataType::DubiousForFirstNTime) {
        llvm::Constant* check_times_const =
            llvm::ConstantInt::get(int32_type, check_times);
        llvm::MDNode* check_times_node = llvm::MDNode::get(
            ctx, llvm::ConstantAsMetadata::get(check_times_const));
        i->setMetadata("miao.memAccess.checkTimes", check_times_node);
    }
}