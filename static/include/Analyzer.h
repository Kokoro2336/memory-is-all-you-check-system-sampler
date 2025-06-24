// 分析InstructionStateManager , 给出相应报告
#pragma once

#include <llvm/IR/Function.h>
#include <llvm/IR/Instruction.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include <fstream>   // 新增: 用于文件输出流
#include <iostream>  // 新增: 用于控制台输出 (std::cout, std::cerr)
#include <string>    // 新增: 用于文件路径

#define StateManager InstructionStateManager::getInstance()
// Forward declarations
namespace llvm {
class Instruction;
class Function;
class Module;
}  // namespace llvm

// MetadataType
enum class MetadataType {
    Safe = 0,
    DubiousForProbN = 1,
    DubiousForFirstNTime = 2,
    Dangerous = 3,
};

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
    static std::string generateInstructionReport(const llvm::Instruction* I);

    // Generates a detailed report for a specific LLVM Function.
    // It will iterate through all instructions in the function and report their states.
    // will change the instuctions in function (add metadata)
    bool generateFunctionReport(const llvm::Function* F);

    // Iterates through all functions and instructions in a module,
    // reporting on instructions that are deemed "memory instructions".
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

    static void setCaredErrors(const std::vector<std::string>& error_names);

   private:
    std::string output_filepath_;  // 存储输出文件路径
    std::ofstream owned_fout_;     // 如果使用文件输出，则由此对象管理文件流
    std::ostream* out_ptr_;  // 指向实际的输出流 (owned_fout_ 或 std::cout)

    static void addMetadataToInstruction(llvm::Instruction*,
                                         llvm::LLVMContext&);
};