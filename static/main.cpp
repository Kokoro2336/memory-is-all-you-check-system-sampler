#include <llvm/Support/FileSystem.h>
#include <string>
#include "Analyzer.h"
#include "Log.h"
#include "WorkList.h"
#include "llvm/IR/Module.h"
#include "llvm/IRReader/IRReader.h"
#include "llvm/Support/SourceMgr.h"
#include "llvm/Support/raw_ostream.h"

int main(int argc, const char* argv[]) {

    if (argc != 2) {
        CLOG_ERROR("usage : {} test.ll", argv[0]);
        return 1;
    }

    init_logger("logs/app.log");

    llvm::LLVMContext context;
    llvm::SMDiagnostic err;
    std::string test(argv[1]);
    auto module = parseIRFile(test, err, context);
    if (!module) {
        err.print("Error reading IR file", llvm::errs());
        return 1;
    }
    WorkList work_list(module);
    module = work_list.run();
    Analyzer a;
    // 生成报告
    a.generateMemoryInstructionsReport(*module);
    // 加入metadata
    Analyzer::addMetadata(*module);
    // --- 设置修改后LLVM IR的输出文件 ---
    std::string output_file = "output.ll";
    std::error_code ec;
    llvm::raw_fd_ostream out(output_file, ec, llvm::sys::fs::OF_None);
    if (ec) {
        CLOG_ERROR("Could not open file {} for writing: {}", output_file,
                   ec.message());
        return 1;
    }
    // 输出修改后的LLVM IR
    CLOG_INFO("Writing modified LLVM IR to {}", output_file);
    module->print(out, nullptr);
    out.close();
    CLOG_INFO("Analysis completed successfully.");

    return 0;
}