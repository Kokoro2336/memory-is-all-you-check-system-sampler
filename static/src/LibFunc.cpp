// FunctionModels.cpp
#include "LibFunc.h"
#include <llvm/IR/Instructions.h>

#include <cstdio>
#include <memory>
#include <utility>
#include "Checker.h"
#include "ExprEngine.h"
#include "Log.h"
#include "MemRegionManager.h"
#include "SymExpr.h"
#include "SymExprManager.h"
#include "utils.h"

namespace {
using Value = llvm::Value;
void handleMalloc(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine&) {
    // Handle malloc
    Value* size = callInst->getArgOperand(0);
    auto size_expr = ps_->value2SymExpr(size);
    // Create a new symbolic region for the malloc
    auto region = createSymbolicRegion(callInst, size_expr);
    // Create a new LocSymExpr for the ptr returned by malloc
    auto ptr_expr = createLoc(region);  // create a new LocSymExpr
    // Bind the ptr to the environment
    ps_->envBind(callInst, ptr_expr);
    // Add the region to the mallocated regions
    ps_->setMalloced(region);
}
void handleFree(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                ExprEngine& engine) {
    // Handle free
    Value* ptr = callInst->getArgOperand(0);
    auto ptr_expr = ps_->envLookup(ptr);

    // Unbind the region from the store
    if (!PtrChecker::checkFreePtr(*ps_, engine.getSolver(), ptr_expr, callInst,
                                  engine.getCurrentItem().getCallStack(),
                                  nullptr))
        return;
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    ps_->setFreed(symbolic_region);
}
void handleCalloc(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine&) {
    // Handle calloc
    Value* num = callInst->getArgOperand(0);
    Value* size = callInst->getArgOperand(1);
    auto num_expr = ps_->value2SymExpr(num);
    auto size_expr = ps_->value2SymExpr(size);
    auto total_size_expr =
        createBinary(num_expr, size_expr, BinarySymExpr::Op::Mul);
    // Create a new symbolic region for the calloc
    auto region = createSymbolicRegion(callInst, total_size_expr);
    // Create a new LocSymExpr for the ptr returned by calloc
    auto ptr_expr = createLoc(region);  // create a new LocSymExpr
    // Bind the ptr to the environment
    ps_->envBind(callInst, ptr_expr);
    // Add the region to the mallocated regions
    ps_->setMalloced(region);
}
void handleRealloc(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                   ExprEngine& engine) {
    // Handle realloc
    Value* ptr = callInst->getArgOperand(0);
    Value* size = callInst->getArgOperand(1);
    auto ptr_expr = ps_->envLookup(ptr);
    auto size_expr = ps_->value2SymExpr(size);

    // Unbind the region from the store
    if (!PtrChecker::checkFreePtr(*ps_, engine.getSolver(), ptr_expr, callInst,
                                  engine.getCurrentItem().getCallStack(),
                                  nullptr))
        return;
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    ps_->setFreed(symbolic_region);

    // Create a new symbolic region for the realloc
    auto new_region = createSymbolicRegion(callInst, size_expr);
    // Create a new LocSymExpr for the ptr returned by realloc
    auto new_ptr_expr = createLoc(new_region);  // create a new LocSymExpr
    // Bind the new ptr to the environment
    ps_->envBind(callInst, new_ptr_expr);
    // Add the region to the mallocated regions
    ps_->setMalloced(new_region);
}
// 给scanf输入的指针指向的地址绑定一个值 防止触发uninitialized变量检查
void handleScanf(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                 ExprEngine&) {
    // 处理scanf函数调用
    unsigned arg_size = callInst->arg_size();
    for (unsigned i = 1; i < arg_size; ++i) {
        auto* arg = callInst->getArgOperand(i);
        if (arg->getType()->isPointerTy()) {
            auto ptr_expr = ps_->envLookup(arg);
            auto loc = getLocFromPtr(ptr_expr);
            if (loc) {
                // 为指针指向的内存区域绑定一个任意值
                auto uninit_value = createVar(callInst);
                ps_->storeBind(loc, uninit_value);
            } else {
                LOG_WARN("Cannot bind uninitialized value to non-pointer: {}",
                         getInstructionWithDebugInfo(callInst));
            }
        }
    }
}

inline void Memncpy(ProgramState::ProgramStatePtr& ps_, const SymExprPtr& src,
                    const SymExprPtr& dst, const SymExprPtr& size,
                    llvm::CallInst* callInst, ExprEngine& engine) {
    auto& solver = engine.getSolver();
    if (!PtrChecker::checkMemcpy(*ps_, solver, dst, src, callInst,
                                 engine.getCurrentItem().getCallStack(),
                                 size)) {
        return;
    }
    // 将源区域的值复制到目标区域
    auto dest_loc = getLocFromPtr(dst);
    auto src_loc = getLocFromPtr(src);
    if (dest_loc && src_loc) {
        ps_->storeBind(dest_loc, ps_->storeLookup(src_loc));
    } else {
        LOG_ERROR("Invalid memcpy operation: {}",
                  getInstructionWithDebugInfo(callInst));
    }
}

void handleMemcpy(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine& solver) {
    // 处理memcpy函数调用
    auto* dest = callInst->getArgOperand(0);
    auto* src = callInst->getArgOperand(1);
    auto* size = callInst->getArgOperand(2);

    auto dest_expr = ps_->envLookup(dest);
    auto src_expr = ps_->envLookup(src);
    auto size_expr = ps_->value2SymExpr(size);

    return Memncpy(ps_, src_expr, dest_expr, size_expr, callInst, solver);
}

void handleStrncpy(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                   ExprEngine& solver) {
    return handleMemcpy(callInst, ps_, solver);
}

void handleStrcpy(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine& engine) {
    auto& solver = engine.getSolver();
    auto* dest = callInst->getArgOperand(0);
    auto* src = callInst->getArgOperand(1);

    auto dest_expr = ps_->envLookup(dest);
    auto src_expr = ps_->envLookup(src);
    if (!PtrChecker::checkPointer(*ps_, solver, src_expr, BaseFlag, callInst,
                                  engine.getCurrentItem().getCallStack())) {
        return;
    }
    auto src_loc = getLocFromPtr(src_expr);
    auto size_expr = src_loc->size;
    return Memncpy(ps_, src_expr, dest_expr, size_expr, callInst, engine);
}

void handleStrlen(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine& engine) {
    auto& solver = engine.getSolver();
    // 处理strlen函数调用
    auto* str = callInst->getArgOperand(0);
    auto str_expr = ps_->envLookup(str);
    if (!PtrChecker::checkPointer(*ps_, solver, str_expr, 0, callInst,
                                  engine.getCurrentItem().getCallStack())) {
        return;
    }
    auto loc = getLocFromPtr(str_expr);
    // 绑定strlen的结果
    auto size_expr = loc->size;
    // 保守估计除去字符串最后的'\0'字符
    size_expr = createBinary(size_expr, createConst(1), BinarySymExpr::Op::Sub);
    ps_->envBind(callInst, size_expr);
}

void handleSnprintf(llvm::CallInst* callInst,
                    ProgramState::ProgramStatePtr& ps_, ExprEngine& engine) {
    // 处理snprintf函数调用
    auto* buffer = callInst->getArgOperand(0);
    auto* size = callInst->getArgOperand(1);

    auto buffer_expr = ps_->envLookup(buffer);
    auto size_expr = ps_->value2SymExpr(size);

    LOG_INFO("Handle snprintf: buffer={}, size={}",
             getInstructionWithDebugInfo(callInst), size_expr->toString());

    // snprintf可以类似于往buffer中写入accessSize = size_expr的内容
    // 直接使用Store来检查即可
    if (!PtrChecker::checkMemcpyWithOnePtr(
            *ps_, engine.getSolver(), buffer_expr, callInst,
            engine.getCurrentItem().getCallStack(), size_expr)) {
        return;
    }
    // 绑定snprintf的结果
    ps_->envBind(callInst, size_expr);
}

void handleSprintf(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                   ExprEngine& solver) {
    return handleStrcpy(callInst, ps_, solver);
}

void handlePrintf(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine& engine) {
    // 处理printf函数调用
    unsigned arg_size = callInst->arg_size();
    for (unsigned i = 0; i < arg_size; ++i) {
        auto* arg = callInst->getArgOperand(i);
        if (arg->getType()->isPointerTy()) {
            auto ptr_expr = ps_->envLookup(arg);
            PtrChecker::checkPointer(*ps_, engine.getSolver(), ptr_expr,
                                     UseAfterFreeFlag, callInst,
                                     engine.getCurrentItem().getCallStack());
        }
    }
}

void handleUnknownFunc(llvm::CallInst* callInst,
                       ProgramState::ProgramStatePtr& ps_, ExprEngine& engine) {
    // 处理未知函数调用
    unsigned arg_size = callInst->arg_size();
    for (unsigned i = 0; i < arg_size; ++i) {
        auto* arg = callInst->getArgOperand(i);
        if (arg->getType()->isPointerTy()) {
            auto ptr_expr = ps_->envLookup(arg);
            PtrChecker::checkPointer(*ps_, engine.getSolver(), ptr_expr,
                                     UseAfterFreeFlag, callInst,
                                     engine.getCurrentItem().getCallStack());
        }
    }
}

void handleRecv(llvm::CallInst* call_inst, ProgramState::ProgramStatePtr& ps_,
                ExprEngine&) {
    // 处理recv函数调用
    auto* len = call_inst->getArgOperand(2);
    // 保守认为recv的返回值为len
    ps_->envBind(call_inst, ps_->value2SymExpr(len));
}

void handleStrdup(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  ExprEngine&) {
    // 处理strdup函数调用
    auto* str = callInst->getArgOperand(0);
    auto str_expr = ps_->envLookup(str);
    // 检测是不是指针
    if (!str_expr || !str_expr->is<LocSymExpr>()) {
        return;
    }
    // 创建一个新的内存区域(参考malloc)
    auto str_loc_expr = std::static_pointer_cast<LocSymExpr>(str_expr);
    auto size_expr = str_loc_expr->getRegion()->size;
    if (!size_expr)
        return;
    auto region = createSymbolicRegion(callInst, size_expr);
    auto ptr_expr = createLoc(region);  // create a new LocSymExpr
    ps_->setMalloced(region);
    ps_->envBind(callInst, ptr_expr);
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
        {"malloc", handleMalloc},     {"free", handleFree},
        {"realloc", handleRealloc},   {"scanf", handleScanf},
        {"memcpy", handleMemcpy},     {"strcpy", handleStrcpy},
        {"strncpy", handleStrncpy},   {"calloc", handleCalloc},
        {"memmove", handleMemcpy},    {"strlen", handleStrlen},
        {"strcat", handleStrcpy},     {"strncat", handleMemcpy},
        {"snprintf", handleSnprintf}, {"sprintf", handleSprintf},
        {"wscpy", handleStrcpy},      {"wcsncpy", handleStrncpy},
        {"wcscpy", handleStrcpy},     {"wcsncat", handleMemcpy},
        {"wmemcpy", handleMemcpy},    {"wmemmove", handleMemcpy},
        {"wcscat", handleStrcpy},     {"wcslen", handleStrlen},
        {"printf", handlePrintf},     {"recv", handleRecv},
        {"strdup", handleStrdup}
        // 根据需要添加更多函数
    };

    // 批量注册所有处理器
    for (const auto& [name, handler] : handlers) {
        registerModel(name, handler);
    }
}

bool FunctionModelManager::handleCall(llvm::CallInst* call,
                                      ProgramState::ProgramStatePtr& state,
                                      ExprEngine& engine) {
    if (!call->getCalledFunction()) {
        // 间接调用，保守处理
        LOG_DEBUG("Indirect call, conservative handling");
        return false;
    }
    std::string func_name = call->getCalledFunction()->getName().str();
    auto it = modelHandlers_.find(func_name);
    if (it != modelHandlers_.end()) {
        it->second(call, state, engine);
        return true;
    }
    for (const auto& [key, handler] : modelHandlers_) {
        if (func_name.find(key) != std::string::npos) {
            handler(call, state, engine);
            return true;
        }
    }

    // 未知函数，保守处理
    handleUnknownFunc(call, state, engine);
    LOG_DEBUG("Unknown external function: {}", func_name);
    return false;
}