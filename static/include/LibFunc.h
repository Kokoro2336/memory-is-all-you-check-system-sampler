/**
 * @file LibFunc.h
 * @brief 
 * FunctionModelManager类用于管理LLVM IR函数模型处理器。可以注册函数并且通过统一接口分发 
 * 
 */

#pragma once
#include <llvm/IR/Instructions.h>
#include <functional>
#include <map>
#include <string>
#include "ProgramState.h"
#include "Solver.h"

// 函数模型处理器类型
using FunctionModelHandler = std::function<void(
    llvm::CallInst*, ProgramState::ProgramStatePtr&, Solver& solver)>;

class FunctionModelManager {
   public:
    static FunctionModelManager& getInstance() {
        static FunctionModelManager instance;
        return instance;
    }

    // 处理函数调用
    bool handleCall(llvm::CallInst* call, ProgramState::ProgramStatePtr& state,
                    Solver& solver);

   private:
    FunctionModelManager();  // 单例模式
    std::map<std::string, FunctionModelHandler> modelHandlers_;
    // 注册函数处理器
    void registerModel(const std::string& funcName,
                       FunctionModelHandler handler);
    // 初始化常用库函数模型
    void initializeStandardModels();
};