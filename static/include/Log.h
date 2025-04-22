// Logger.h
#pragma once
#include <iostream>
#include <string.h>
#include <fstream>
#include <sstream>
#include <iomanip>
#include <vector>
#include <memory>
#include <stdexcept>
#include <chrono>
#include <execinfo.h>
#include <cxxabi.h>
#include <regex>
#include "SymExpr.h"

enum LogLevel {
    TRACE,
    INFO,
    WARNING,
    ERROR
};

class StackTrace {
    public:
        static std::vector<std::string> Get(int maxDepth = 25) {  // ★ 增加深度到25
            std::vector<std::string> stack;
            void* callstack[maxDepth];
            
            int frames = backtrace(callstack, maxDepth);
            char** symbols = backtrace_symbols(callstack, frames);
    
            // 动态计算需要跳过的帧数（关键修改 ★）
            int skipFrames = 0;
            for (; skipFrames < frames; ++skipFrames) {
                std::string sym(symbols[skipFrames]);
                // 跳过libc和日志系统的调用
                if (sym.find("libc.so") == std::string::npos && 
                    sym.find("Logger") == std::string::npos) {
                    break;
                }
            }
    
            for (int i = skipFrames; i < frames; ++i) {  // ★ 动态跳过系统帧
                char* demangled = nullptr;
                std::string symbol = symbols[i];
                
                size_t start = symbol.find('(');
                size_t end = symbol.find('+');
                if (start != std::string::npos && end != std::string::npos) {
                    char* name = strndup(symbol.c_str() + start + 1, end - start - 1);
                    int status;
                    demangled = abi::__cxa_demangle(name, nullptr, nullptr, &status);
                    free(name);
                }
    
                stack.push_back(demangled ? demangled : symbol);
                free(demangled);
            }
            
            free(symbols);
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

    std::unique_ptr<std::ostream> outputStream;
    LogLevel currentLevel = INFO;
    bool enableStackTrace = false;

    class LogStream {
        Logger& m_logger;
        LogLevel m_level;
        std::ostringstream m_oss;
        bool m_active;

    public:
        LogStream(Logger& logger, LogLevel level) 
            : m_logger(logger), 
              m_level(level),
              m_active(level >= logger.currentLevel) {
            if(m_active) {
                m_oss << LevelTag() << " \033[0m" << CurrentTime() << " ";
            }
        }

        ~LogStream() {
            if(m_active) {
                // 添加调用栈信息
                if(m_logger.enableStackTrace && m_level == TRACE) {
                    auto stack = StackTrace::Get();
                    m_oss << StackTrace::Format(stack, 4); // 跳过日志系统栈帧
                }

                // 获取最终日志消息
                std::string msg = m_oss.str();

                // 文件输出处理
                if(m_logger.outputStream) {
                    // 移除颜色代码
                    static const std::regex color_regex("\033\\[[0-9;]*m");
                    *m_logger.outputStream << std::regex_replace(msg, color_regex, "") << std::endl;
                } else {
                    std::cout << msg << std::endl;
                }
            }
        }

        template<typename T>
        LogStream& operator<<(const T& value) {
            if(m_active) {
                m_oss << value;
            }
            return *this;
        }

        // 处理流式操作符
        LogStream& operator<<(std::ostream& (*manip)(std::ostream&)) {
            if(m_active) {
                manip(m_oss);
            }
            return *this;
        }

    private:
        std::string LevelTag() {
            switch(m_level) {
                case TRACE:   return "\033[36m[TRACE]";
                case INFO:    return "\033[32m[INFO] ";
                case WARNING: return "\033[33m[WARN] ";
                case ERROR:   return "\033[31m[ERROR]";
                default:      return "\033[0m[UNKNOWN]";
            }
        }

        std::string CurrentTime() {
            auto now = std::chrono::system_clock::now();
            auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                now.time_since_epoch()) % 1000;
            auto timer = std::chrono::system_clock::to_time_t(now);
            std::tm bt = *std::localtime(&timer);

            std::ostringstream oss;
            oss << std::put_time(&bt, "%Y-%m-%d %H:%M:%S")
                << '.' << std::setfill('0') << std::setw(3) << ms.count();
            return oss.str();
        }
    };

public:
    void SetLogFile(const std::string& filename) {
        outputStream = std::make_unique<std::ofstream>(filename);
    }

    void SetLogLevel(LogLevel level) { currentLevel = level; }
    void EnableStackTrace(bool enable) { enableStackTrace = enable; }

    LogStream Log(LogLevel level) {
        return LogStream(*this, level);
    }

    static Logger& Instance() {
        static Logger instance;
        return instance;
    }
};

#define LOG_DEBUG   Logger::Instance().Log(TRACE)
#define LOG_INFO    Logger::Instance().Log(INFO) 
#define LOG_WARN    Logger::Instance().Log(WARNING)
#define LOG_ERROR   Logger::Instance().Log(ERROR)