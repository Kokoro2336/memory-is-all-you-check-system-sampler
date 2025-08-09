/**
 * @brief
 * Analyzer类用于对LLVM IR模块中的函数和指令进行内存安全静态分析与报告生成。
 *
 * 主要功能包括：
 * - 遍历模块、函数和指令，检测并统计内存相关的潜在错误，输出详细分析报告（支持文件或控制台输出）。
 * - 支持为指令批量添加静态分析元数据（如安全等级），便于后续插桩或动态检测。
 * - 提供关心错误类型的筛选功能，实现有针对性的分析。
 * - 适用于LLVM IR代码的自动化内存安全分析与结果输出。
 */

#pragma once

#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include <fstream>   // 新增: 用于文件输出流
#include <iostream>  // 新增: 用于控制台输出 (std::cout, std::cerr)
#include <nlohmann/json.hpp>
#include <string>  // 新增: 用于文件路径

#define StateManager InstructionStateManager::getInstance()
namespace llvm {
class Instruction;
class Function;
class Module;
}  // namespace llvm

using json = nlohmann::json;

// MetadataType
enum class MetadataType {
    Safe = 0,
    DubiousForProbN = 1,
    DubiousForFirstNTime = 2,
    Dangerous = 3,
};

class Analyzer {
   public:
    explicit Analyzer(const std::string& output_filepath = "",
                      const std::string& json_output_filepath = "")
        : output_filepath_(output_filepath),
          json_output_filepath_(json_output_filepath),
          out_ptr_(&std::cout) {  // 默认指向 std::cout
        if (!output_filepath_.empty()) {
            owned_fout_.open(output_filepath_);
            if (owned_fout_.is_open()) {
                out_ptr_ = &owned_fout_;
            }
        }
    }

    ~Analyzer() {
        if (owned_fout_.is_open()) {
            owned_fout_.close();
        }
    }

    bool generateFunctionReport(const llvm::Function* F);

    void generateMemoryInstructionsReport(const llvm::Module& M) {
        int total_errors = 0;
        for (const auto& f : M) {
            if (f.isDeclaration()) {
                continue;  // 跳过声明函数
            }
            if (generateFunctionReport(&f))
                total_errors++;
        }
        *out_ptr_ << "Total Functions with Memory errors: "
                  << std::to_string(total_errors) << "\n";
    }

    static void addMetadata(llvm::Module& M) {
        auto& ctx = M.getContext();
        for (auto& f : M) {
            if (f.isDeclaration()) {
                continue;  // 跳过声明函数
            }
            for (auto& bb : f) {
                for (auto& i : bb) {
                    addMetadataToInstruction(&i, ctx);
                }
            }
        }
    }

    void generateJsonReport(const llvm::Module& M) {
        if (json_output_filepath_.empty()) {
            return;
        }
        json report_json;
        for (const auto& f : M) {
            if (f.isDeclaration()) {
                continue;  // 跳过声明函数
            }
            auto json = generateJsonReportForFunction(&f);
            if (json.is_null()) {
                continue;  // 如果没有错误或警告，跳过
            }
            report_json[f.getName().str()] = json;
        }

        std::ofstream json_file(json_output_filepath_);
        if (!json_file.is_open()) {
            std::cerr << "Error opening JSON output file: "
                      << json_output_filepath_ << std::endl;
            return;
        }
        json_file << report_json.dump(4);  // 美化输出
        json_file.close();
    }

    static void setCaredErrors(const std::vector<std::string>& error_names);

   private:
    std::string output_filepath_;  // 存储输出文件路径
    std::string json_output_filepath_;
    std::ofstream owned_fout_;  // 如果使用文件输出，则由此对象管理文件流
    std::ostream* out_ptr_;     // 指向实际的输出流 (owned_fout_ 或 std::cout)

    static json generateInstructionJson(const llvm::Instruction* I);
    static json generateJsonReportForFunction(const llvm::Function* F);
    static std::string generateInstructionReport(const llvm::Instruction* I);

    static void addMetadataToInstruction(llvm::Instruction*,
                                         llvm::LLVMContext&);
};