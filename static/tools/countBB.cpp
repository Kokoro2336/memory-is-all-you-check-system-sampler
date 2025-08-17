// 统计传入ir文件基本块数目
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>
#include <llvm/IRReader/IRReader.h>
#include <llvm/Support/SourceMgr.h>
#include <iostream>

int main(int argc, char* argv[]) {
    if (argc != 2) {
        std::cerr << "Usage: countBB <input.ll or input.bc>\n";
        return 1;
    }
    const char* ir_file = argv[1];

    llvm::LLVMContext context;
    llvm::SMDiagnostic err;
    std::unique_ptr<llvm::Module> module =
        llvm::parseIRFile(ir_file, err, context);
    if (!module) {
        err.print("countBB", llvm::errs());
        return 1;
    }

    size_t bb_count = 0;
    for (const auto& func : module->functions()) {
        for (const auto& bb : func) {
            ++bb_count;
        }
    }
    std::cout << "BasicBlock count: " << bb_count << std::endl;
    return 0;
}