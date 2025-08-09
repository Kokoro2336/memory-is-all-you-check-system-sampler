#pragma once

#include <cstddef>        // 需要 size_t
#include "CheckResult.h"  // 需要 Error 枚举的定义

struct ErrorInstance {
    Error errorType;
    size_t callStackId;

    ErrorInstance(Error type, size_t id) : errorType(type), callStackId(id) {}

    // 为了能放入 std::set 并自动去重，我们需要提供 operator<
    bool operator<(const ErrorInstance& other) const {
        if (errorType != other.errorType) {
            return errorType < other.errorType;
        }
        return callStackId < other.callStackId;
    }
};