#pragma once

#include <llvm/ADT/DenseMap.h>
#include "PathConstraints.h"
#include "SymExpr.h"
#include "def.h"
#include "z3++.h"

// 管理符号表达式,全局单例
class SymbolManager {
   public:
    // 使用裸指针性能更好，同时防止无法释放
    z3::context ctx;
    z3::solver solver;

    SymbolManager() : solver(ctx) {}
    z3::expr getZ3Expr(const SymExprPtr& expr);
    z3::expr getStaticNum(ConstType value);
    bool CheckFeasible(PathConstraints& pathConstraints);
    bool CheckFeasible(PathConstraints& pathConstraints,
                       const SymExprPtr& expr);

   private:
    llvm::DenseMap<SymExpr*, z3::expr> exprCache_;
    llvm::DenseMap<ConstType, z3::expr> constCache_;
    // 对各个类型的表达式单独进行处理
    z3::expr getZ3(const VarSymExprPtr& expr);
    z3::expr getZ3(const BinarySymExprPtr& expr);
    z3::expr getZ3(const CompareSymExprPtr& expr);
    z3::expr getZ3(const RangeSymExprPtr& expr);
    z3::expr getZ3(const LocSymExprPtr& expr);
};
