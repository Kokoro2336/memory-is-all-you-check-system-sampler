// Logger.h
#pragma once
#include <cxxabi.h>
#include <execinfo.h>
#include <string.h>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <regex>
#include <sstream>
#include <vector>
#include "absl/strings/match.h"

enum LogLevel { TRACE, INFO, WARNING, ERROR };

class StackTrace {
   public:
    static std::vector<std::string> Get(int maxDepth = 25) {  // ★ 增加深度到25
        std::vector<std::string> stack;
        void* callstack[maxDepth];

        int frames = backtrace(callstack, maxDepth);
        char** symbols = backtrace_symbols(callstack, frames);

        // 动态计算需要跳过的帧数（关键修改 ★）
        int skip_frames = 0;
        for (; skip_frames < frames; ++skip_frames) {
            std::string sym(symbols[skip_frames]);
            // 跳过libc和日志系统的调用
            if (!absl::StrContains(sym, "libc.so") &&
                !absl::StrContains(sym, "Logger")) {
                break;
            }
        }

        for (int i = skip_frames; i < frames; ++i) {  // ★ 动态跳过系统帧
            char* demangled = nullptr;
            std::string symbol = symbols[i];

            size_t start = symbol.find('(');
            size_t end = symbol.find('+');
            if (start != std::string::npos && end != std::string::npos) {
                char* name =
                    strndup(symbol.c_str() + start + 1, end - start - 1);
                int status;
                demangled =
                    abi::__cxa_demangle(name, nullptr, nullptr, &status);
                free(name);
            }

            stack.push_back(demangled ? demangled : symbol);
            free(demangled);
        }

        free(static_cast<void*>(symbols));
        return stack;
    }

    static std::string Format(const std::vector<std::string>& stack,
                              int keepFrames = 6) {  // ★ 改为保留最近N帧
        std::stringstream ss;
        ss << "\nCall Stack (recent first):";

        const int total = stack.size();
        const int start = total > keepFrames ? total - keepFrames : 0;

        for (int i = start, idx = 0; i < total; ++i, ++idx) {
            ss << "\n#" << std::setw(2) << idx << "  " << stack[i];
        }
        return ss.str();
    }
};

class Logger {
    class LogStream;  // 前向声明

    std::unique_ptr<std::ostream> outputStream_;
    LogLevel currentLevel_ = INFO;
    bool enableStackTrace_ = true;

    class LogStream {
        Logger& m_logger_;
        LogLevel m_level_;
        std::ostringstream m_oss_;
        bool m_active_;

       public:
        LogStream(Logger& logger, LogLevel level)
            : m_logger_(logger),
              m_level_(level),
              m_active_(level >= logger.currentLevel_) {
            if (m_active_) {
                m_oss_ << LevelTag() << " \033[0m";
            }
        }

        ~LogStream() {
            if (m_active_) {
                // 添加调用栈信息
                if (m_logger_.enableStackTrace_ && m_level_ == TRACE) {
                    auto stack = StackTrace::Get();
                    m_oss_ << StackTrace::Format(stack, 4);  // 跳过日志系统栈帧
                }

                // 获取最终日志消息
                std::string msg = m_oss_.str();

                // 文件输出处理
                if (m_logger_.outputStream_) {
                    // 移除颜色代码
                    static const std::regex ColorRegex("\033\\[[0-9;]*m");
                    *m_logger_.outputStream_
                        << std::regex_replace(msg, ColorRegex, "") << std::endl;
                } else {
                    std::cout << msg << std::endl;
                }
            }
        }

        template <typename T>
        LogStream& operator<<(const T& value) {
            if (m_active_) {
                m_oss_ << value;
            }
            return *this;
        }

        // 处理流式操作符
        LogStream& operator<<(std::ostream& (*manip)(std::ostream&)) {
            if (m_active_) {
                manip(m_oss_);
            }
            return *this;
        }

       private:
        std::string LevelTag() {
            switch (m_level_) {
                case TRACE:
                    return "\033[36m[TRACE]";
                case INFO:
                    return "\033[32m[INFO] ";
                case WARNING:
                    return "\033[33m[WARN] ";
                case ERROR:
                    return "\033[31m[ERROR]";
                default:
                    return "\033[0m[UNKNOWN]";
            }
        }

        static std::string CurrentTime() {
            auto now = std::chrono::system_clock::now();
            auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                          now.time_since_epoch()) %
                      1000;
            auto timer = std::chrono::system_clock::to_time_t(now);
            std::tm bt = *std::localtime(&timer);

            std::ostringstream oss;
            oss << std::put_time(&bt, "%Y-%m-%d %H:%M:%S") << '.'
                << std::setfill('0') << std::setw(3) << ms.count();
            return oss.str();
        }
    };

   public:
    void SetLogFile(const std::string& filename) {
        outputStream_ = std::make_unique<std::ofstream>(filename);
    }

    void SetLogLevel(LogLevel level) { currentLevel_ = level; }
    void EnableStackTrace(bool enable) { enableStackTrace_ = enable; }

    LogStream Log(LogLevel level) { return LogStream(*this, level); }

    static Logger& Instance() {
        static Logger instance;
        return instance;
    }
};

#define LOG_DEBUG Logger::Instance().Log(TRACE) << "[" << __func__ << "]:"
#define LOG_INFO Logger::Instance().Log(INFO) << "[" << __func__ << "]:"
#define LOG_WARN Logger::Instance().Log(WARNING) << "[" << __func__ << "]:"
#define LOG_ERROR Logger::Instance().Log(ERROR) << "[" << __func__ << "]:"

#define LOG(info) \
    { LOG_INFO << (info); }
// 使用红色输出错误信息
#define ERROR(err) {LOG_ERROR << (err)}
// 使用黄色输出警告信息
#define WARN(warn) {LOG_WARN << (warn)}

#define ASSERT(cond, format, ...)                                       \
    {                                                                   \
        if (!(cond)) {                                                  \
            LOG_ERROR << "Assertion failed: " << #cond << " " << format \
                      << std::endl;                                     \
            exit(1);                                                    \
        }                                                               \
    }

#define PASS(msg) \
    { LOG_INFO << (msg); }
