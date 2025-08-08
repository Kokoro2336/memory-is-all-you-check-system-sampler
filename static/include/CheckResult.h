/**
 * @brief 
 * CheckerResult类用于表示内存安全检查的结果，包括状态和错误类型。
 */

#pragma once
#include <string>
enum class CheckerStatus {
    Success,
    Warning,
    Error,
};
inline std::string CheckerStatus2String(CheckerStatus status) {
    switch (status) {
        case CheckerStatus::Success:
            return "Success";
        case CheckerStatus::Warning:
            return "Warning";
        case CheckerStatus::Error:
            return "Error";
    }
    return "Unknown Status";
}
enum class Error {
    None,
    NotPointerType,
    NullPtrDereference,
    UseAfterFree,
    DoubleFree,
    InvalidFree,
    HeapOverflow,
    LoadFromUninitializedMemory,
    MemoryLeak,
    // 哨兵
    MaxErrorType
};
inline std::string Error2String(Error error) {
    switch (error) {
        case Error::None:
            return "No Error";
        case Error::NotPointerType:
            return "Not a Pointer Type";
        case Error::NullPtrDereference:
            return "Null Pointer Dereference";
        case Error::UseAfterFree:
            return "Use After Free";
        case Error::DoubleFree:
            return "Double Free";
        case Error::InvalidFree:
            return "Invalid Free";
        case Error::HeapOverflow:
            return "Heap Overflow";
        case Error::LoadFromUninitializedMemory:
            return "Load From Uninitialized Memory";
        case Error::MemoryLeak:
            return "Memory Leak";
        default:
            return "Unknown Error";
    }
}

struct CheckerResult {

    CheckerStatus status;
    Error error;

    CheckerResult(CheckerStatus s, Error err) : status(s), error(err) {}

    static CheckerResult GenSuccess() {
        return CheckerResult(CheckerStatus::Success, Error::None);
    }
    static CheckerResult GenWarning(Error err) {
        return CheckerResult(CheckerStatus::Warning, err);
    }
    static CheckerResult GenError(Error err) {
        return CheckerResult(CheckerStatus::Error, err);
    }

    std::string toString() const {
        return "[" + CheckerStatus2String(status) +
               "] : " + Error2String(error);
    }
};
