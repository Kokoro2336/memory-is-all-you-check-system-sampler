#include "SymExpr.h"
#include <llvm/IR/Constants.h>
#include <llvm/Support/Casting.h>
#include "SymbolManager.h"

namespace {
IdType unique_var_id = 0;
}

SymExpr::SymExpr(Kind k, bool unknown)
    : id(unique_var_id++), kind(k), unknown(unknown) {}

SymExpr::~SymExpr() {
    SYMCACHE().removeExpr(id);
}

bool LocSymExpr::compareNull(llvm::Value* value) const {
    if (llvm::isa<llvm::ConstantPointerNull>(value)) {
        return isNull();
    }
    if (llvm::isa<llvm::ConstantInt>(value)) {
        // 如果是常量整数，检查是否为0
        auto* const_int = llvm::cast<llvm::ConstantInt>(value);
        return const_int->isZero() && isNull();
    }
    return false;
}