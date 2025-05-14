#pragma once
#include <spdlog/async.h>
#include <spdlog/sinks/basic_file_sink.h>
#include <spdlog/sinks/stdout_color_sinks.h>
#include <spdlog/spdlog.h>
#include <filesystem>
#include <iostream>

// 初始化日志系统 - 默认输出到文件
inline void init_logger(const std::string& log_file = "logs/app.log") {
    try {
        // 确保日志目录存在
        if (!log_file.empty()) {
            auto path = std::filesystem::path(log_file);
            auto dir = path.parent_path();
            if (!dir.empty() && !std::filesystem::exists(dir)) {
                std::filesystem::create_directories(dir);
            }
        }

        // 线程池配置 - 8192条消息缓冲，1个工作线程
        spdlog::init_thread_pool(8192, 1);

        std::vector<spdlog::sink_ptr> sinks;

        // 文件日志接收器
        if (!log_file.empty()) {
            auto file_sink =
                std::make_shared<spdlog::sinks::basic_file_sink_mt>(log_file,
                                                                    true);
            file_sink->set_level(spdlog::level::trace);
            sinks.push_back(file_sink);
        } else {
            // 如果没有指定文件，依然创建一个控制台接收器作为后备
            auto console_sink =
                std::make_shared<spdlog::sinks::stdout_color_sink_mt>();
            console_sink->set_level(spdlog::level::trace);
            sinks.push_back(console_sink);
        }

        // 创建异步logger
        auto async_logger = std::make_shared<spdlog::async_logger>(
            "file_logger", sinks.begin(), sinks.end(), spdlog::thread_pool(),
            spdlog::async_overflow_policy::block);

        async_logger->set_level(
            spdlog::level::debug);  // 设置为debug级别以捕获所有调试信息
        async_logger->set_pattern("[%Y-%m-%d %H:%M:%S.%e] [%^%l%$] [%s:%#] %v");

        spdlog::set_default_logger(async_logger);
        spdlog::flush_on(spdlog::level::err);
    } catch (const spdlog::spdlog_ex& ex) {
        std::cerr << "Log initialization failed: " << ex.what() << std::endl;
    }
}

// 创建彩色控制台专用logger (用于程序结果输出)
inline std::shared_ptr<spdlog::logger> get_console_logger() {
    static std::shared_ptr<spdlog::logger> console_logger = nullptr;

    if (!console_logger) {
        try {
            auto color_sink =
                std::make_shared<spdlog::sinks::stdout_color_sink_mt>();
            console_logger =
                std::make_shared<spdlog::logger>("console_logger", color_sink);

            // 设置为同步模式，确保立即输出
            console_logger->set_level(spdlog::level::trace);
            console_logger->set_pattern("%v");  // 只输出消息本身，不要额外信息
        } catch (const spdlog::spdlog_ex& ex) {
            std::cerr << "Console logger initialization failed: " << ex.what()
                      << std::endl;
        }
    }

    return console_logger;
}

// 普通日志宏 - 输出到文件
#define LOG_DEBUG(...) SPDLOG_INFO(__VA_ARGS__)
#define LOG_INFO(...) SPDLOG_INFO(__VA_ARGS__)
#define LOG_WARN(...) SPDLOG_WARN(__VA_ARGS__)
#define LOG_ERROR(...) SPDLOG_ERROR(__VA_ARGS__)

// 控制台日志宏 - 带颜色输出到终端，用于程序结果展示(同时也输出到日志 )
// 青色(调试)
#define CLOG_DEBUG(...)                                                \
    do {                                                               \
        get_console_logger()->info("\033[36m[{}] \033[0m{}", __func__, \
                                   fmt::format(__VA_ARGS__));          \
        LOG_DEBUG(__VA_ARGS__);                                        \
    } while (0)

// 绿色(信息)
#define CLOG_INFO(...)                                                 \
    do {                                                               \
        get_console_logger()->info("\033[32m[{}] \033[0m{}", __func__, \
                                   fmt::format(__VA_ARGS__));          \
        LOG_INFO(__VA_ARGS__);                                         \
    } while (0)

// 黄色(警告)
#define CLOG_WARN(...)                                                 \
    do {                                                               \
        get_console_logger()->info("\033[33m[{}] \033[0m{}", __func__, \
                                   fmt::format(__VA_ARGS__));          \
        LOG_WARN(__VA_ARGS__);                                         \
    } while (0)

// 红色(错误)
#define CLOG_ERROR(...)                                                \
    do {                                                               \
        get_console_logger()->info("\033[31m[{}] \033[0m{}", __func__, \
                                   fmt::format(__VA_ARGS__));          \
        LOG_ERROR(__VA_ARGS__);                                        \
    } while (0)

// 紫色(结果)
#define CLOG_RESULT(...)                                               \
    do {                                                               \
        get_console_logger()->info("\033[35m[{}] \033[0m{}", __func__, \
                                   fmt::format(__VA_ARGS__));          \
        LOG_INFO(__VA_ARGS__);                                         \
    } while (0)

// 重置终端颜色
#define CLOG_RESET() get_console_logger()->info("\033[0m")

#define ASSERT(cond, format, ...)                                          \
    if (!(cond)) {                                                         \
        LOG_ERROR("Assertion failed: {}, " format, #cond, ##__VA_ARGS__);  \
        CLOG_ERROR("Assertion failed: {}, " format, #cond, ##__VA_ARGS__); \
        exit(1);                                                           \
    }
