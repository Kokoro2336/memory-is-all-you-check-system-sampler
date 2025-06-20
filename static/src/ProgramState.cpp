#include "ProgramState.h"
#include <llvm/IR/Constant.h>
#include <llvm/IR/Constants.h>
#include <llvm/Support/Casting.h>
#include "MemoryRegionFactory.h"
#include "SymExpr.h"
#include "SymExprFactory.h"

SymExprPtr ProgramState::value2SymExpr(llvm::Value* V) {
    // 首先尝试从环境中查找
    auto ptr = env_.lookup(V);
    if (ptr) {
        return ptr;
    }
    // Constant
    if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(V)) {
        ptr = createConst(ci->getValue().getZExtValue());
    }
    if (llvm::dyn_cast<llvm::ConstantPointerNull>(V)) {
        ptr = createConst(0);
    }
    return ptr;
}

SymExprPtr ProgramState::value2SymExprOrNew(llvm::Value* V) {
    // 首先尝试从环境中查找
    auto ptr = value2SymExpr(V);
    if (ptr) {
        return ptr;
    }
    return SymExprFactory::createVar(V->getName().str());
}

void ProgramState::initializeGlobals(llvm::Module* M) {

    for (auto& gv : M->globals()) {
        if (gv.hasInitializer()) {
            //TODO(qiuy):支持更多种类的初始化
            // 获取全局变量大小
            uint64_t size = DL.getTypeAllocSize(gv.getValueType());
            auto size_expr = createConst(size);
            // 创建全局变量区域
            auto region = MemoryRegionFactory::createGlobal(&gv, size_expr);
            // 为变量设置初始值
            auto* initializer = gv.getInitializer();
            LOG_INFO("Initialize global variable: {} ,size = {}",
                     gv.getName().str(), size);
            if (initializer->isZeroValue()) {
                // 零初始化
                memoryManager_.storeBind(region, createConst(0));
            } else if (auto* ci =
                           llvm::dyn_cast<llvm::ConstantInt>(initializer)) {
                // 整数常量初始化
                memoryManager_.storeBind(region,
                                         createConst(ci->getZExtValue()));
            } else {
                // 其他类型初始化 - 可以根据需要扩展
                auto symbol_name = "global_" + gv.getName().str();
                memoryManager_.storeBind(
                    region, SymExprFactory::createVar(symbol_name));
            }
            // 绑定到环境
            envBind(&gv, SymExprFactory::createLoc(region));
        }
    }
}