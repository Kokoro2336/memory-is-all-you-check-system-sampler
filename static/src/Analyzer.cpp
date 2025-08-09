#include "Analyzer.h"
#include <llvm/IR/Constants.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Metadata.h>
#include <llvm/IR/Type.h>
#include <algorithm>
#include <map>
#include <string>
#include <unordered_set>
#include "AnalysisManger.h"
#include "CheckResult.h"
#include "InstructionStateManager.h"
#include "config.h"

namespace {
// 关注的错误
std::unordered_set<Error> cares_errors = {
    Error::DoubleFree, Error::HeapOverflow, Error::UseAfterFree,
    Error::InvalidFree, Error::MemoryLeak};
std::map<std::string, Error> error_map = {{"DoubleFree", Error::DoubleFree},
                                          {"HeapOverflow", Error::HeapOverflow},
                                          {"UseAfterFree", Error::UseAfterFree},
                                          {"InvalidFree", Error::InvalidFree},
                                          {"MemoryLeak", Error::MemoryLeak}};
// 元数据类型
struct Metadata {
    MetadataType type = MetadataType::Safe;  // 元数据类型
    int N = 0;                               // 检测次数或概率
};
// 根据配置和状态生成metadata逻辑
Metadata generateMetadata(const InstructionState& state,
                          const MetadataRuleConfig& config) {
    const auto& errors = state.errorCounts;
    const auto& warnings = state.warningCounts;
    // 只关心 cares_errors 中的错
    // 一般一条指令只会有一种错误/警告
    int total_errors = 0;
    for (const auto& [error, count] : errors) {
        if (cares_errors.contains(error)) {
            total_errors += count;
        }
    }
    int total_warnings = 0;
    for (const auto& [warning, count] : warnings) {
        if (cares_errors.contains(warning)) {
            total_warnings += count;
        }
    }
    int execution_times = state.executionCount;

    // --- 逻辑判断 ---
    Metadata m{MetadataType::Safe, 0};

    // 0. 无错误无警告 -> Safe
    if (total_errors == 0 && total_warnings == 0) {
        m.type = MetadataType::Safe;
    }
    // 1. 错误占比高 -> Dangerous
    else if (total_errors > 0 &&
             (static_cast<double>(total_errors) / execution_times) >
                 config.error_dangerous_threshold_ratio) {
        m.type = MetadataType::Dangerous;
    }
    // 2. 存在错误但占比不高 -> DubiousForFirstNTime
    else if (total_errors > 0) {
        m.type = MetadataType::DubiousForFirstNTime;
        m.N = config.error_dubious_first_n_times;
    }
    // 3. 无错误，但有警告
    else {
        double warning_ratio =
            static_cast<double>(total_warnings) / execution_times;
        // 3.1 警告占比非常高 -> Dangerous
        if (warning_ratio > config.warning_dangerous_threshold_ratio) {
            m.type = MetadataType::Dangerous;
        }
        // 3.2 警告占比非常小 -> DubiousForFirstNTime
        else if (warning_ratio < config.warning_dubious_first_n_min_ratio) {
            m.type = MetadataType::DubiousForFirstNTime;
            m.N = config.warning_dubious_first_n_times;
        }
        // 3.3 警告占比适中 -> DubiousForProbN
        else {
            m.type = MetadataType::DubiousForProbN;
            // 检测概率为 warning_ratio 的倒数，故N为 (int)(1/warning_ratio)且至少为2
            m.N = static_cast<int>(1.0 / warning_ratio);
            m.N = std::max(m.N, 2);
        }
    }
    return m;
}
}  // namespace

void Analyzer::setCaredErrors(const std::vector<std::string>& error_names) {

    if (!error_names.empty()) {
        cares_errors.clear();
        for (const auto& name : error_names) {
            auto it = error_map.find(name);
            if (it != error_map.end()) {
                cares_errors.insert(it->second);
            } else {
                llvm::errs()
                    << "Warning: Unknown error type specified: " << name
                    << "\n";
            }
        }
    }
    // 如果 error_names 为空，则使用默认列表
}

std::string Analyzer::generateInstructionReport(const llvm::Instruction* I) {
    // Check if the instruction is a memory instruction
    auto state_opt = StateManager.getInstructionState(I);

    if (state_opt.has_value()) {
        auto* state = state_opt.value();
        // 选取出在意的错误和警告

        decltype(state->errorCounts) cared_errors;
        for (const auto& [error, count] : state->errorCounts) {
            if (cares_errors.contains(error)) {
                cared_errors[error] = count;
            }
        }
        decltype(state->warningCounts) cared_warnings;
        for (const auto& [warning, count] : state->warningCounts) {
            if (cares_errors.contains(warning)) {
                cared_warnings[warning] = count;
            }
        }

        if (cared_errors.empty() && cared_warnings.empty()) {
            // 如果这个指令是安全的，就不输出
            return "";
        }
        // Generate report for the memory instruction
        std::ostringstream oss;
        oss << "Instruction: " << getInstructionWithDebugInfo(I) << "\n";
        oss << "{" << "\n";
        oss << "\tExecution Count: " << state->executionCount << "\n";
        if (!cared_errors.empty()) {
            oss << "\tErrors:\n";
            for (const auto& [error, count] : cared_errors) {
                oss << "\t\t" << Error2String(error) << ": " << count
                    << " times\n";
            }
        }
        if (!cared_warnings.empty()) {
            oss << "\tWarnings:\n";
            for (const auto& [warning, count] : cared_warnings) {
                oss << "\t\t" << Error2String(warning) << ": " << count
                    << " times\n";
            }
        }
        oss << "}\n";
        return oss.str();
    }
    return "";
}

bool Analyzer::generateFunctionReport(const llvm::Function* F) {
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
        *out_ptr_ << "Total Errors : " << std::to_string(reports.size())
                  << "\n";
        *out_ptr_ << "----------------------------------------\n";
        // 输出所有指令的报告
        for (const auto& report : reports) {
            *out_ptr_ << report;
        }
        *out_ptr_ << "----------------------------------------\n";
        return true;  // 有报告输出
    }
    // 如果没有报告输出，返回false
    return false;
}

void Analyzer::addMetadataToInstruction(llvm::Instruction* i,
                                        llvm::LLVMContext& ctx) {
    auto state_opt = StateManager.getInstructionState(i);

    if (!state_opt.has_value()) {
        return;  // No state, no metadata based on this logic
    }

    const auto* state = state_opt.value();
    auto meta_data =
        generateMetadata(*state, Config::getInstance().metadata_rule_config);

    // --- 添加元数据 ---

    auto type = meta_data.type;
    int check_times = meta_data.N;
    int probal = meta_data.N;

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

json Analyzer::generateInstructionJson(const llvm::Instruction* I) {
    auto state_opt = StateManager.getInstructionState(I);
    if (!state_opt.has_value()) {
        return json{};
    }

    auto* state = state_opt.value();
    decltype(state->errorCounts) cared_errors;
    decltype(state->warningCounts) cared_warnings;
    // 取出在意的错误和警告
    for (const auto& [error, count] : state->errorCounts) {
        if (cares_errors.contains(error)) {
            cared_errors[error] = count;
        }
    }
    for (const auto& [warning, count] : state->warningCounts) {
        if (cares_errors.contains(warning)) {
            cared_warnings[warning] = count;
        }
    }

    if (cared_errors.empty() && cared_warnings.empty()) {
        return json{};  // 如果没有错误和警告，返回空json
    }
    // 生成json报告
    json j;
    j["instruction"] = getInstructionWithDebugInfo(I);
    j["source_code"] = AnalysisManager::getSourceCode(I);
    j["execution_count"] = state->executionCount;

    // 添加错误和警告信息
    if (!cared_errors.empty()) {
        json errors_json;
        for (const auto& [error, count] : cared_errors) {
            errors_json[Error2String(error)] = count;
        }
        j["errors"] = errors_json;
    }

    if (!cared_warnings.empty()) {
        json warnings_json;
        for (const auto& [warning, count] : cared_warnings) {
            warnings_json[Error2String(warning)] = count;
        }
        j["warnings"] = warnings_json;
    }

    return j;
}

json Analyzer::generateJsonReportForFunction(const llvm::Function* F) {
    json function_json;
    json instructions_json = json::array();
    bool has_issues = false;
    for (const auto& bb : *F) {
        for (const auto& i : bb) {
            // 生成指令的json报告
            auto instruction_json = generateInstructionJson(&i);
            if (!instruction_json.empty()) {
                instructions_json.push_back(instruction_json);
                has_issues = true;  // 有问题的指令
            }
        }
    }

    if (has_issues) {
        // 获取函数信息，包括源码
        function_json["function_name"] = F->getName().str();
        // 尝试获取函数的源码作为上下文
        function_json["source_code"] = AnalysisManager::getSourceCode(F);
        function_json["issues"] = instructions_json;
    }

    return function_json;
}