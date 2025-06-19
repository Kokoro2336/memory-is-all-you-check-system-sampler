#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>
#include <llvm/IRReader/IRReader.h>
#include <llvm/Support/FileSystem.h>
#include <llvm/Support/SourceMgr.h>
#include <llvm/Support/raw_ostream.h>

#include "Analyzer.h"
#include "Log.h"
#include "WorkList.h"
#include "config.h"
#include "cxxopts.hpp"  // 确保 cxxopts.hpp 在您的包含路径中

// 假设您的主要处理逻辑在这个函数中
namespace {
int run_analysis(
    const std::string& ir_file,
    const std::string& toml_config_file,  // Can be empty if not provided
    const std::string&
        report_output_target,  // "CONSOLE", "NO_REPORT", or filename
    const std::string&
        metadata_output_file,  // filename or empty if not requested
    bool generate_metadata, const std::string& start_function) {
    std::cout << "\n--- Running Analysis ---" << std::endl;
    std::cout << "IR File: " << ir_file << std::endl;

    std::cout << "Using config file: " << toml_config_file << std::endl;
    CONFIG.parse(toml_config_file);
    init_logger(CONFIG.program_config.log_path);
    std::cout << "Log path: " << CONFIG.program_config.log_path << std::endl;
    std::cout << "Start function: " << start_function << std::endl;

    llvm::LLVMContext context;
    llvm::SMDiagnostic err;
    auto module = llvm::parseIRFile(ir_file, err, context);
    if (!module) {
        err.print("Error reading IR file", llvm::errs());
        return 1;
    }
    WorkList work_list(module);
    module = work_list.run(start_function);

    if (report_output_target != "NO_REPORT") {
        auto report_file =
            report_output_target == "CONSOLE" ? "" : report_output_target;
        Analyzer analyzer(report_file);
        analyzer.generateMemoryInstructionsReport(*module);
    }

    if (generate_metadata) {
        std::error_code ec;
        llvm::raw_fd_ostream out(metadata_output_file, ec,
                                 llvm::sys::fs::OF_None);
        if (ec) {
            CLOG_ERROR("Could not open file {} for writing: {}",
                       metadata_output_file, ec.message());
            return 1;
        }

        Analyzer::addMetadata(*module);
        module->print(out, nullptr);
        out.close();
        std::cout << "Write modified LLVM IR to " << metadata_output_file
                  << "\n";
    }
    std::cout << "Analysis completed successfully.\n";
    return 0;
}
}  // namespace

int main(int argc, char* argv[]) {
    cxxopts::Options options("miayc", "Static analyzer for LLVM IR files.");

    options.set_width(100);

    const std::string console_sentinel =
        "::CONSOLE::";  // 用于内部标记控制台输出

    options.add_options()("h,help", "Print usage information.")(
        "t,toml", "Path to the TOML configuration file (optional).",
        cxxopts::value<std::string>())(
        "r,report",
        "Generate a report. Outputs to the specified file. If no file is "
        "specified after the flag, outputs to the console.",
        cxxopts::value<std::string>()->implicit_value(console_sentinel))(
        "m,metadata", "Generate metadata and output to the specified file.",
        cxxopts::value<std::string>())("ir-file",
                                       "Input LLVM IR file path (required).",
                                       cxxopts::value<std::string>())(
        "s,start", "Start function name (optional)",
        cxxopts::value<std::string>()->default_value("main"));

    options.parse_positional({"ir-file"});
    options.positional_help("<input_ir_file>");

    cxxopts::ParseResult result;
    try {
        result = options.parse(argc, argv);
    } catch (const cxxopts::exceptions::exception& e) {
        std::cerr << "Error parsing options: " << e.what() << std::endl;
        std::cerr << options.help() << std::endl;
        return 1;
    }

    if (result.count("help") != 0U) {
        std::cout << options.help() << std::endl;
        return 0;
    }

    // --- 验证和提取参数 ---

    // 1. IR 文件 (位置参数, 必需)
    if (result.count("ir-file") == 0U) {
        std::cerr << "Error: Input IR file is required." << std::endl;
        std::cout << options.help() << std::endl;
        return 1;
    }
    std::string ir_file = result["ir-file"].as<std::string>();

    // 2. TOML 配置文件 (-t, --toml, 可选)
    std::string toml_config_file;  // 默认为空字符串
    if (result.count("toml") != 0U) {
        toml_config_file = result["toml"].as<std::string>();
    }

    // 3. 报告输出 (-r, --report, 可选)
    std::string report_output_target = "NO_REPORT";  // 如果未指定 -r
    if (result.count("report") != 0U) {
        std::string report_val = result["report"].as<std::string>();
        if (report_val == console_sentinel) {
            report_output_target = "CONSOLE";
        } else {
            report_output_target = report_val;
        }
    }

    // 4. 元数据输出 (-m, --metadata, 可选)
    std::string metadata_output_file;
    bool generate_metadata = false;
    if (result.count("metadata") != 0U) {
        metadata_output_file = result["metadata"].as<std::string>();
        if (metadata_output_file.empty()) {
            std::cerr << "Error: Metadata output file (-m, --metadata) "
                         "requires a file path if the flag is present."
                      << std::endl;
            std::cout << options.help() << std::endl;
            return 1;
        }
        generate_metadata = true;
    }

    // 5. 启动函数名 (-s, --start, 可选)
    std::string start_function = result["start"].as<std::string>();
    if (start_function.empty()) {
        std::cout
            << "Warning: Start function name is empty, defaulting to 'main'."
            << std::endl;
    }

    // --- 打印解析的参数 (用于调试) ---
    std::cout << "--- Parsed Arguments ---" << std::endl;
    std::cout << "Input IR File: " << ir_file << std::endl;
    if (!toml_config_file.empty()) {
        std::cout << "TOML Config File: " << toml_config_file << std::endl;
    } else {
        std::cout << "TOML Config File: Not provided (using defaults)"
                  << std::endl;
    }
    std::cout << "Report Target: " << report_output_target << std::endl;
    if (generate_metadata) {
        std::cout << "Metadata Output File: " << metadata_output_file
                  << std::endl;
    } else {
        std::cout << "Metadata: Not requested" << std::endl;
    }

    return run_analysis(ir_file, toml_config_file, report_output_target,
                        metadata_output_file, generate_metadata,
                        start_function);
}