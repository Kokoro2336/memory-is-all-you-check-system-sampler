#include "ProgramState.h"
#include <llvm/IR/Constant.h>
#include <llvm/IR/Constants.h>
#include <llvm/Support/Casting.h>
#include "SymExpr.h"
// #include "debug.h"
// #include "utils.h"

void ProgramState::processBasicBlock(llvm::BasicBlock* BB) {
    // 暂时只能处理一个基本块，不添加其他的工作项
    for (auto& instruction : *BB) {
        // LOG("Processing instruction: " +
        //     getInstructionWithDebugInfo(&instruction));
        transfer(instruction);
    }
}

void ProgramState::processLoopHeader(llvm::BasicBlock*, llvm::Loop*) {
    // waiting for impl
}

inline void ProgramState::transfer(llvm::Instruction& I) {
    tv_.visit(I);
}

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
    return ptr;
}

SymExprPtr ProgramState::value2SymExprOrNew(llvm::Value* V) {
    // 首先尝试从环境中查找
    if (auto expr = env_.lookup(V)) {
        return expr;
    }
    SymExprPtr ptr = nullptr;
    // Constant
    if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(V)) {
        ptr = createConst(ci->getValue().getZExtValue());
    } else {
        ptr = createVar(V->getName().str());
    }
    return ptr;
}