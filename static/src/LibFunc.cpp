// FunctionModels.cpp
#include "LibFunc.h"

#include <memory>
#include <utility>
#include "Checker.h"
#include "Log.h"
#include "SymExpr.h"
#include "utils.h"

namespace {
using Value = llvm::Value;
void handleMalloc(llvm::CallInst* callInst,
                  ProgramState::ProgramStatePtr& ps_) {
    // Handle malloc
    Value* size = callInst->getArgOperand(0);
    auto size_expr = ps_->value2SymExpr(size);
    // Create a new symbolic region for the malloc
    auto region = ps_->createSymbolicRegion(callInst, size_expr);
    // Create a new LocSymExpr for the ptr returned by malloc
    auto ptr_expr = ps_->createLoc(region);  // create a new LocSymExpr
    // Bind the ptr to the environment
    ps_->envBind(callInst, ptr_expr);
    // Add the region to the mallocated regions
    ps_->mallocatedRegions.insert(region);
}
void handleFree(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_) {
    // Handle free
    Value* ptr = callInst->getArgOperand(0);
    auto ptr_expr = ps_->envLookup(ptr);

    // Unbind the region from the store
    if (!PtrChecker::checkFreePtr(*ps_, ptr_expr, callInst, nullptr))
        return;
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    symbolic_region->setFreed();
}
void handleCalloc(llvm::CallInst* callInst,
                  ProgramState::ProgramStatePtr& ps_) {
    // Handle calloc
    Value* num = callInst->getArgOperand(0);
    Value* size = callInst->getArgOperand(1);
    auto num_expr = ps_->value2SymExpr(num);
    auto size_expr = ps_->value2SymExpr(size);
    auto total_size_expr =
        ps_->createBinary(num_expr, size_expr, BinarySymExpr::Op::Mul);
    // Create a new symbolic region for the calloc
    auto region = ps_->createSymbolicRegion(callInst, total_size_expr);
    // Create a new LocSymExpr for the ptr returned by calloc
    auto ptr_expr = ps_->createLoc(region);  // create a new LocSymExpr
    // Bind the ptr to the environment
    ps_->envBind(callInst, ptr_expr);
    // Add the region to the mallocated regions
    ps_->mallocatedRegions.insert(region);
}
void handleRealloc(llvm::CallInst* callInst,
                   ProgramState::ProgramStatePtr& ps_) {
    // Handle realloc
    Value* ptr = callInst->getArgOperand(0);
    Value* size = callInst->getArgOperand(1);
    auto ptr_expr = ps_->envLookup(ptr);
    auto size_expr = ps_->value2SymExpr(size);

    // Unbind the region from the store
    if (!PtrChecker::checkFreePtr(*ps_, ptr_expr, callInst, nullptr))
        return;
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    symbolic_region->setFreed();

    // Create a new symbolic region for the realloc
    auto new_region = ps_->createSymbolicRegion(callInst, size_expr);
    // Create a new LocSymExpr for the ptr returned by realloc
    auto new_ptr_expr = ps_->createLoc(new_region);  // create a new LocSymExpr
    // Bind the new ptr to the environment
    ps_->envBind(callInst, new_ptr_expr);
    // Add the region to the mallocated regions
    ps_->mallocatedRegions.insert(new_region);
}
// 给scanf输入的指针指向的地址绑定一个值 防止触发uninitialized变量检查
void handleScanf(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_) {
    // 处理scanf函数调用
    unsigned arg_size = callInst->arg_size();
    for (unsigned i = 1; i < arg_size; ++i) {
        auto* arg = callInst->getArgOperand(i);
        if (arg->getType()->isPointerTy()) {
            auto ptr_expr = ps_->envLookup(arg);
            auto loc = getLocFromPtr(ptr_expr);
            if (loc) {
                // 为指针指向的内存区域绑定一个任意值
                auto uninit_value = ps_->createVar("scanf");
                ps_->storeBind(loc, uninit_value);
            } else {
                LOG_WARN("Cannot bind uninitialized value to non-pointer: {}",
                         getInstructionWithDebugInfo(callInst));
            }
        }
    }
}

void handleMemcpy(llvm::CallInst* callInst,
                  ProgramState::ProgramStatePtr& ps_) {
    // 处理memcpy函数调用
    auto* dest = callInst->getArgOperand(0);
    auto* src = callInst->getArgOperand(1);
    auto* size = callInst->getArgOperand(2);

    auto dest_expr = ps_->envLookup(dest);
    auto src_expr = ps_->envLookup(src);
    auto size_expr = ps_->value2SymExpr(size);

    if (!PtrChecker::checkLoadPtr(*ps_, src_expr, callInst, size_expr) ||
        !PtrChecker::checkStorePtr(*ps_, dest_expr, callInst, size_expr)) {
        return;
    }

    // 将源区域的值复制到目标区域
    auto dest_loc = getLocFromPtr(dest_expr);
    auto src_loc = getLocFromPtr(src_expr);
    if (dest_loc && src_loc) {
        ps_->storeBind(dest_loc, ps_->storeLookup(src_loc));
    } else {
        LOG_WARN("Invalid memcpy operation: {}",
                 getInstructionWithDebugInfo(callInst));
    }
}

void handleStrncpy(llvm::CallInst* callInst,
                   ProgramState::ProgramStatePtr& ps_) {
    return handleMemcpy(callInst, ps_);
}

void handleStrcpy(llvm::CallInst* callInst,
                  ProgramState::ProgramStatePtr& ps_) {
    auto* dest = callInst->getArgOperand(0);
    auto* src = callInst->getArgOperand(1);

    auto dest_expr = ps_->envLookup(dest);
    auto src_expr = ps_->envLookup(src);
    auto src_loc = getLocFromPtr(src_expr);
    if (!src_loc) {
        LOG_ERROR("src ptr is not correct !");
        return;
    }
    auto size_expr = src_loc->size;

    if (!PtrChecker::checkLoadPtr(*ps_, src_expr, callInst, size_expr) ||
        !PtrChecker::checkStorePtr(*ps_, dest_expr, callInst, size_expr)) {
        return;
    }

    // 将源区域的值复制到目标区域
    // BUG(qiuy) 这里只复制了base ptr，应该把所有范围内的子区域也复制一遍
    auto dest_loc = getLocFromPtr(dest_expr);
    if (dest_loc && src_loc) {
        ps_->storeBind(dest_loc, ps_->storeLookup(src_loc));
    } else {
        LOG_WARN("Invalid memcpy operation: {}",
                 getInstructionWithDebugInfo(callInst));
    }
}

}  // namespace

FunctionModelManager::FunctionModelManager() {
    initializeStandardModels();
}

void FunctionModelManager::registerModel(const std::string& funcName,
                                         FunctionModelHandler handler) {
    modelHandlers_[funcName] = std::move(handler);
}

void FunctionModelManager::initializeStandardModels() {
    // 使用初始化列表
    const std::pair<std::string, FunctionModelHandler> handlers[] = {
        {"malloc", handleMalloc},   {"free", handleFree},
        {"realloc", handleRealloc}, {"scanf", handleScanf},
        {"memcpy", handleMemcpy},   {"strcpy", handleStrcpy},
        {"strncpy", handleStrncpy}, {"calloc", handleCalloc},
        // 根据需要添加更多函数
    };

    // 批量注册所有处理器
    for (const auto& [name, handler] : handlers) {
        registerModel(name, handler);
    }
}

bool FunctionModelManager::handleCall(llvm::CallInst* call,
                                      ProgramState::ProgramStatePtr& state) {
    if (!call->getCalledFunction()) {
        // 间接调用，保守处理
        LOG_DEBUG("Indirect call, conservative handling");
        return false;
    }

    std::string func_name = call->getCalledFunction()->getName().str();
    for (const auto& [key, handler] : modelHandlers_) {
        if (func_name.find(key) != std::string::npos) {
            handler(call, state);
            return true;
        }
    }

    // 未知函数，保守处理
    LOG_DEBUG("Unknown external function: {}", func_name);
    return false;
}