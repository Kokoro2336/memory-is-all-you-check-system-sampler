#pragma once

#include <llvm/ADT/DenseMap.h>
#include <optional>
#include "PathConstraints.h"
#include "SymExpr.h"
#include "def.h"
#include "z3++.h"

// 管理符号表达式,全局单例
class SymbolManager {
   public:
    llvm::DenseMap<IdType, z3::expr> exprCache;
    llvm::DenseMap<ConstType, z3::expr> constCache;

    z3::context ctx;
    z3::solver solver;

    SymbolManager() : solver(ctx) {}
    z3::expr getZ3Expr(const SymExpr::SymExprPtr& expr);
    z3::expr getStaticNum(ConstType value);
    // 通过id获取z3表达式,可能会返回空值(还未缓存)
    std::optional<z3::expr> getZ3Expr(IdType id);
    bool CheckFeasible(PathConstraints& pathConstraints);
    bool CheckFeasible(PathConstraints& pathConstraints,
                       const SymExpr::SymExprPtr& expr);
};
