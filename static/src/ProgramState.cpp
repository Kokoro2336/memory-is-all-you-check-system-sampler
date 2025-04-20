#include "ProgramState.h"
#include <llvm/IR/Constant.h>
#include <llvm/IR/Constants.h>
#include <llvm/Support/Casting.h>
#include "SymExpr.h"

void ProgramState::processBasicBlock(llvm::BasicBlock* BB) {
    for (auto& instruction : *BB) {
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
    if (auto expr = env_.lookup(V)) {
        return expr;
    }
    // 生成一个新的 SymExpr
    SymExprPtr ptr = nullptr;
    // Constant
    if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(V)) {
        ptr = std::make_shared<ConstSymExpr>(ci->getValue().getZExtValue());
    } else {
        ptr = std::make_shared<VarSymExpr>(V->getName().str());
    }
    return ptr;
}