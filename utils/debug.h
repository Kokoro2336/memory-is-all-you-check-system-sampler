#pragma once
#define DEBUG
#include <iostream>
#ifdef DEBUG
// 输出函数名以及format信息
#define LOG(info)                                                    \
    {                                                                \
        std::cerr << "[LOG] :" << " [ " << __func__ << " ] " << info \
                  << std::endl;                                      \
    }
// 使用红色输出错误信息
#define ERROR(err)                                                           \
    {                                                                        \
        std::cerr << "\033[31m" << "[ERROR] :" << " [ " << __func__ << " ] " \
                  << err << "\033[0m" << std::endl;                          \
    }
// 使用黄色输出警告信息
#define WARN(warn)                                                          \
    {                                                                       \
        std::cerr << "\033[33m" << "[WARN] :" << " [ " << __func__ << " ] " \
                  << warn << "\033[0m" << std::endl;                        \
    }

#define ASSERT(cond, format, ...)                                       \
    {                                                                   \
        if (!(cond)) {                                                  \
            std::cerr << "[" << __func__ << "] "                        \
                      << "Assertion failed: " << #cond << " " << format \
                      << std::endl;                                     \
            exit(1);                                                    \
        }                                                               \
    }

#endif
