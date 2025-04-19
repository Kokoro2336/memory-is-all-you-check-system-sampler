#include "../include/SymExpr.h"
#include <cassert>
#include <optional>
#include <string>
#include "../include/SymbolManager.h"
#include "debug.h"

namespace {
int64_t unique_id = 0;
int64_t unique_var_id = 0;
}  // namespace

SymExpr::SymExpr() : id_(unique_id++) {}

z3::expr ConstSymExpr::getZ3Expr(SymbolManager& SM) const {
    return SM.ctx.int_val(value_);
}

z3::expr VarSymExpr::getZ3Expr(SymbolManager& SM) const {
    std::string name = "var" + std::to_string(unique_var_id++);
    z3::expr var = SM.ctx.int_const(name.c_str());
    return var;
}

z3::expr BinarySymExpr::getZ3Expr(SymbolManager& SM) const {
    z3::expr left_expr = SM.getZ3Expr(lhs_);
    z3::expr right_expr = SM.getZ3Expr(rhs_);
    switch (op_) {
        case Op::Add:
            return left_expr + right_expr;
        case Op::Sub:
            return left_expr - right_expr;
        case Op::Mul:
            return left_expr * right_expr;
        case Op::Div:
            return left_expr / right_expr;
        default:
            assert(0);
    }
}

z3::expr CompareSymExpr::getZ3Expr(SymbolManager& SM) const {
    z3::expr left_expr = SM.getZ3Expr(lhs_);
    z3::expr right_expr = SM.getZ3Expr(rhs_);
    switch (op_) {
        case Op::Eq:
            return left_expr == right_expr;
        case Op::Ne:
            return left_expr != right_expr;
        case Op::Lt:
            return left_expr < right_expr;
        case Op::Le:
            return left_expr <= right_expr;
        case Op::Gt:
            return left_expr > right_expr;
        case Op::Ge:
            return left_expr >= right_expr;
        default:
            assert(0);
    }
}

z3::expr LocSymExpr::getZ3Expr(SymbolManager& SM) const {
    return VarSymExpr::getZ3Expr(SM);
}

z3::expr RangeSymExpr::getZ3Expr(SymbolManager& SM) const {
    return VarSymExpr::getZ3Expr(SM);
}

z3::expr RangeSymExpr::getRangeConstraint(SymbolManager& SM) const {
    z3::expr low_expr = SM.getZ3Expr(low_);
    z3::expr high_expr = SM.getZ3Expr(high_);
    // 必须保证已经为var分配了z3表达式
    auto var = SM.getZ3Expr(id_);
    if (var == std::nullopt)
        ASSERT(0, "在使用范围约束之前必须先为范围约束分配z3表达式");
    return SM.ctx.bool_val(*var >= low_expr && *var <= high_expr).simplify();
}