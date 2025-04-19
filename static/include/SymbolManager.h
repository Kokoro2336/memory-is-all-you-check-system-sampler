#pragma once

#include <llvm/ADT/DenseMap.h>
#include "PathConstraints.h"
#include "SymExpr.h"
#include "z3++.h"

// 管理符号表达式,全局单例
class SymbolManager {
   public:
    llvm::DenseMap<SymExpr::SymExprPtr, z3::expr> exprCache;
    llvm::DenseMap<ConstSymExpr::ConstType, z3::expr> constCache;

    z3::context ctx;
    z3::solver solver;

    SymbolManager() : solver(ctx) {}
    z3::expr getZ3Expr(SymExpr::SymExprPtr expr);
    bool CheckFeasible(PathConstraints& pathConstraints);
    bool CheckFeasible(PathConstraints& pathConstraints,
                       SymExpr::SymExprPtr expr);

   private:
    z3::expr getConstZ3Expr(ConstSymExpr::ConstSymExprPtr expr);
};
