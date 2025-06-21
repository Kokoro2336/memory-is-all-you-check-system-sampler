#include "ProgramState.h"
#include <llvm/IR/Constant.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Module.h>
#include <llvm/Support/Casting.h>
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
