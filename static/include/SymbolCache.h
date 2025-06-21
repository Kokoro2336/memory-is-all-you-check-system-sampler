#pragma once

#include <unordered_map>
#include "SymExpr.h"
#include "z3++.h"

class SymbolCache {
   public:
    explicit SymbolCache(z3::context& ctx) : ctx_(ctx) {}
    z3::expr getZ3Expr(const SymExprPtr& expr);
    z3::expr getStaticNum(ConstType value);
    void removeExpr(IdType id) {
        auto it = exprCache_.find(id);
        if (it != exprCache_.end()) {
            exprCache_.erase(it);
        }
    }

   private:
    z3::context& ctx_;
    std::unordered_map<IdType, z3::expr> exprCache_;  // 用id作为key
    std::unordered_map<ConstType, z3::expr> constCache_;

    z3::expr getZ3(const VarSymExprPtr& expr);
    z3::expr getZ3(const BinarySymExprPtr& expr);
    z3::expr getZ3(const CompareSymExprPtr& expr);
    z3::expr getZ3(const RangeSymExprPtr& expr);
    z3::expr getZ3(const LocSymExprPtr& expr);
};