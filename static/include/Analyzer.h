// 分析InstructionStateManager , 给出相应报告
#pragma once

#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/Module.h>
#include "InstructionStateManager.h"
#include "utils.h"

#include <fstream>   // 新增: 用于文件输出流
#include <iostream>  // 新增: 用于控制台输出 (std::cout, std::cerr)
#include <string>    // 新增: 用于文件路径
#include <vector>

#define StateManager InstructionStateManager::getInstance()
// Forward declarations
namespace llvm {
class Instruction;
class Function;
class Module;
}  // namespace llvm

class Analyzer {
   public:
    // Constructor: if output_filepath is empty, output to std::cout.
    // Otherwise, output to the specified file.
    explicit Analyzer(const std::string& output_filepath = "")
        : output_filepath_(output_filepath),
          out_ptr_(&std::cout) {  // 默认指向 std::cout
        if (!output_filepath_.empty()) {
            owned_fout_.open(output_filepath_);
            if (owned_fout_.is_open()) {
                out_ptr_ = &owned_fout_;
            }
        }
    }

    // Destructor to close the file stream if it was opened
    ~Analyzer() {
        if (owned_fout_.is_open()) {
            owned_fout_.close();
        }
    }

    // Generates a report for a single instruction, focusing on memory-related aspects if applicable.
    // 注意: 此方法的实现 (在 .cpp 文件中) 需要修改为使用 *out_ptr_ 进行输出。
    static std::string generateInstructionReport(const llvm::Instruction* I) {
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
            oss << "\tErrors:\n";
            for (const auto& [error, count] : state->errorCounts) {
                oss << "\t\t" << Error2String(error) << ": " << count << "\n";
            }
            oss << "\tWarnings:\n";
            for (const auto& [warning, count] : state->warningCounts) {
                oss << "\t\t" << Error2String(warning) << ": " << count << "\n";
            }
            oss << "}\n";
            return oss.str();
        }
        // 如果没有状态信息，说明这个指令不是内存相关的指令
        return "";
    }

    // Generates a detailed report for a specific LLVM Function.
    // It will iterate through all instructions in the function and report their states.
    void generateFunctionReport(const llvm::Function* F) const {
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
            *out_ptr_ << "\n";  // 添加一个空行分隔不同函数的报告
        } else {
            *out_ptr_ << "Function: " << F->getName().str()
                      << " has no memory instructions.\n";
        }
    }

    // Iterates through all functions and instructions in a module,
    // reporting on instructions that are deemed "memory instructions".
    void generateMemoryInstructionsReport(const llvm::Module& M) const {
        for (const auto& f : M) {
            if (f.isDeclaration()) {
                continue;  // 跳过声明函数
            }
            generateFunctionReport(&f);
        }
    }

   private:
    std::string output_filepath_;  // 存储输出文件路径
    std::ofstream owned_fout_;  // 如果使用文件输出，则由此对象管理文件流
    std::ostream* out_ptr_;  // 指向实际的输出流 (owned_fout_ 或 std::cout)
};