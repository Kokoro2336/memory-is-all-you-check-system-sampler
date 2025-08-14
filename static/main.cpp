#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>
#include <llvm/IRReader/IRReader.h>
#include <llvm/Support/FileSystem.h>
#include <llvm/Support/SourceMgr.h>
#include <llvm/Support/raw_ostream.h>

#include "Analyzer.h"
#include "ExprEngine.h"
#include "Log.h"
#include "config.h"
#include "cxxopts.hpp"

namespace {

struct AnalysisOptions {
    std::string ir_file;
    std::string toml_config_file;
    std::string report_output_target;
    std::string metadata_output_file;
    bool generate_metadata = false;
    std::string start_function;
    std::vector<std::string> specified_errors;
    int loop_analysis_level = 1;
    std::string json_output_filepath;
    int step = 6000;
};

int run_analysis(const AnalysisOptions& opts) {
    std::cout << "\n--- Running Analysis ---" << std::endl;
    std::cout << "IR File: " << opts.ir_file << std::endl;
    std::cout << "Using config file: " << opts.toml_config_file << std::endl;
    CONFIG.parse(opts.toml_config_file);
    init_logger(CONFIG.program_config.log_path);
    std::cout << "Log path: " << CONFIG.program_config.log_path << std::endl;
    std::cout << "Start function: " << opts.start_function << std::endl;

    llvm::LLVMContext context;
    llvm::SMDiagnostic err;
    auto module = llvm::parseIRFile(opts.ir_file, err, context);
    if (!module) {
        err.print("Error reading IR file", llvm::errs());
        return 1;
    }
    switch (opts.loop_analysis_level) {
        case 1:
            CONFIG.program_config.max_loop_times = 11;
            break;
        case 2:
            CONFIG.program_config.max_loop_times = 51;
            break;
        case 3:
            CONFIG.program_config.max_loop_times = 101;
            break;
        default:
            CONFIG.program_config.max_loop_times = 11;
            break;
    }
    ExprEngine work_list(module, opts.step);
    module = work_list.run(opts.start_function);

    if (!opts.specified_errors.empty()) {
        Analyzer::setCaredErrors(opts.specified_errors);
        std::cout << "Caring about errors: ";
        for (const auto& error : opts.specified_errors) {
            std::cout << error << " ";
        }
        std::cout << "\n";
    }

    if (opts.report_output_target != "NO_REPORT") {
        auto report_file = opts.report_output_target == "CONSOLE"
                               ? ""
                               : opts.report_output_target;
        Analyzer analyzer(report_file, opts.json_output_filepath);
        analyzer.generateMemoryInstructionsReport(*module);
        analyzer.generateJsonReport(*module);
    }

    if (opts.generate_metadata) {
        std::error_code ec;
        llvm::raw_fd_ostream out(opts.metadata_output_file, ec,
                                 llvm::sys::fs::OF_None);
        if (ec) {
            CLOG_ERROR("Could not open file {} for writing: {}",
                       opts.metadata_output_file, ec.message());
            return 1;
        }

        Analyzer::addMetadata(*module);
        module->print(out, nullptr);
        out.close();
        std::cout << "Write modified LLVM IR to " << opts.metadata_output_file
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
        cxxopts::value<std::string>()->default_value(""))(
        "e,errors",
        "Specify which errors to care about.(Options : DoubleFree, "
        "HeapOverflow, UseAfterFree, InvalidFree) ",
        cxxopts::value<std::vector<std::string>>())(
        "l,loop",
        "Loop analysis level. from 1 to 3, default is 1. "
        "1: Basic, 2: Intermediate, 3: Advanced.",
        cxxopts::value<int>()->default_value("1"))(
        "j,json", "Path to the JSON output file (optional).",
        cxxopts::value<std::string>())(
        "step", "ExprEngine max step",
        cxxopts::value<int>()->default_value("6000"));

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

    // 1. IR 文件 (位置参数, 必需)
    if (!static_cast<bool>(result.count("ir-file"))) {
        std::cerr << "Error: Input IR file is required." << std::endl;
        std::cout << options.help() << std::endl;
        return 1;
    }
    std::string ir_file = result["ir-file"].as<std::string>();

    // 2. TOML 配置文件 (-t, --toml, 可选)
    std::string toml_config_file;  // 默认为空字符串
    if (static_cast<bool>(result.count("toml"))) {
        toml_config_file = result["toml"].as<std::string>();
    }

    // 3. 报告输出 (-r, --report, 可选)
    std::string report_output_target = "NO_REPORT";  // 如果未指定 -r
    if (static_cast<bool>(result.count("report"))) {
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
    if (static_cast<bool>(result.count("metadata"))) {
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
    // 6. 关注的错误 (-e, --error, 可选)
    std::vector<std::string> specified_errors;
    if (static_cast<bool>(result.count("errors"))) {
        specified_errors = result["errors"].as<std::vector<std::string>>();
    }

    if (specified_errors.empty()) {
        std::cout << "No specific errors specified to care about. "
                  << "Defaulting to all errors." << std::endl;
    }

    // 7. 循环分析级别 (-l, --loop, 可选)
    int loop_analysis_level = result["loop"].as<int>();
    if (loop_analysis_level < 1 || loop_analysis_level > 3) {
        std::cerr << "Error: Loop analysis level must be between 1 and 3."
                  << std::endl;
        std::cout << options.help() << std::endl;
        return 1;
    }

    // 8. json文件目录(-j.--json，可选)
    std::string json_output_filepath;
    if (static_cast<bool>(result.count("json"))) {
        json_output_filepath = result["json"].as<std::string>();
    }

    // 9. 默认step数
    int step = result["step"].as<int>();

    AnalysisOptions opts;
    opts.ir_file = ir_file;
    opts.toml_config_file = toml_config_file;
    opts.report_output_target = report_output_target;
    opts.metadata_output_file = metadata_output_file;
    opts.generate_metadata = generate_metadata;
    opts.start_function = start_function;
    opts.specified_errors = specified_errors;
    opts.loop_analysis_level = loop_analysis_level;
    opts.json_output_filepath = json_output_filepath;
    opts.step = step;

    return run_analysis(opts);
}