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
    int total_issues = 0;
    for (const auto& instance : state.getResults()) {
        if (cares_errors.contains(instance.errorType)) {
            total_issues++;
        }
    }
    int execution_times = state.executionCount;

    // --- 逻辑判断 ---
    Metadata m{.type = MetadataType::Safe, .N = 0};

    // 0. 无问题 -> Safe
    if (total_issues == 0) {
        m.type = MetadataType::Safe;
        return m;
    }

    double issue_ratio = static_cast<double>(total_issues) / execution_times;

    // 1. 问题占比高 -> Dangerous
    // (使用一个统一的阈值，或者可以根据配置区分error/warning)
    if (issue_ratio > config.error_dangerous_threshold_ratio) {
        m.type = MetadataType::Dangerous;
    }
    // 2. 问题占比非常小 -> DubiousForFirstNTime
    else if (issue_ratio < config.warning_dubious_first_n_min_ratio) {
        m.type = MetadataType::DubiousForFirstNTime;
        m.N = config.warning_dubious_first_n_times;
    }
    // 3. 问题占比适中 -> DubiousForProbN
    else {
        m.type = MetadataType::DubiousForProbN;
        m.N = std::max(static_cast<int>(1.0 / issue_ratio), 2);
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
    auto state_opt = StateManager.getInstructionState(I);

    if (!state_opt.has_value()) {
        return "";
    }

    auto* state = state_opt.value();

    std::vector<ErrorInstance> cared_results;
    for (const auto& instance : state->getResults()) {
        if (cares_errors.contains(instance.errorType)) {
            cared_results.push_back(instance);
        }
    }

    if (cared_results.empty()) {
        return "";  // 如果没有关心的错误，就不输出
    }

    std::ostringstream oss;
    oss << "Instruction: " << getInstructionWithDebugInfo(I) << "\n";
    oss << "{" << "\n";
    oss << "\tExecution Count: " << state->executionCount << "\n";

    if (!cared_results.empty()) {
        oss << "\tIssues (" << cared_results.size() << " total):\n";
        // 为了更好的可读性，我们可以按错误类型分组
        std::map<Error, std::vector<size_t>> grouped_issues;
        for (const auto& instance : cared_results) {
            grouped_issues[instance.errorType].push_back(instance.callStackId);
        }

        for (const auto& [error, stack_ids] : grouped_issues) {
            oss << "\t\t" << Error2String(error) << ": " << stack_ids.size()
                << " times (with "
                << std::set<size_t>(stack_ids.begin(), stack_ids.end()).size()
                << " unique call stacks)\n";
        }
    }

    oss << "}\n";
    return oss.str();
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
        i->setMetadata(
            "nosanitize",
            llvm::MDNode::get(
                ctx, llvm::ConstantAsMetadata::get(llvm::ConstantInt::get(
                         llvm::Type::getInt32Ty(ctx), 1))));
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
        i->setMetadata(
            "nosanitize",
            llvm::MDNode::get(
                ctx, llvm::ConstantAsMetadata::get(llvm::ConstantInt::get(
                         llvm::Type::getInt32Ty(ctx), 1))));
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

    // --- FIX START: Adapt to new InstructionState ---
    std::vector<ErrorInstance> cared_results;
    for (const auto& instance : state->getResults()) {
        if (cares_errors.contains(instance.errorType)) {
            cared_results.push_back(instance);
        }
    }

    if (cared_results.empty()) {
        return json{};  // 如果没有关心的错误，返回空json
    }
    // --- FIX END ---

    json j;
    j["instruction"] = getInstructionWithDebugInfo(I);
    j["source_code"] = AnalysisManager::getSourceCode(I);
    j["execution_count"] = state->executionCount;

    // --- FIX START: Add detailed issues with call stacks to JSON ---
    json issues_json = json::array();
    for (const auto& instance : cared_results) {
        json issue_entry;
        issue_entry["error_type"] = Error2String(instance.errorType);

        // 如果有调用栈，就序列化它
        if (instance.callStackId > 0) {  // ID 0 是空栈
            const auto& stack =
                InstructionStateManager::getInstance().getCallStackById(
                    instance.callStackId);
            json stack_json = json::array();
            for (const auto& frame : stack) {
                // 将每个调用帧转换为有用的信息
                if (frame.callInst == nullptr) {
                    stack_json.push_back(frame.functionName);
                    continue;
                }
                stack_json.push_back(
                    getInstructionWithDebugInfo(frame.callInst));
            }
            issue_entry["call_stack"] = stack_json;
        }
        issues_json.push_back(issue_entry);
    }
    j["issues"] = issues_json;
    // --- FIX END ---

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