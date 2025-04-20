#include "SymbolManager.h"
#include <memory>

#include "SymExpr.h"
#include "debug.h"

namespace {
int64_t unique_var_id = 0;
}

// 所有相同常数共用一个z3表达式
z3::expr SymbolManager::getStaticNum(ConstType value) {
    auto it = constCache_.find(value);
    if (it == constCache_.end()) {
        z3::expr z3_expr = ctx.int_val(value);
        constCache_.insert({value, z3_expr});
        return z3_expr;
    }
    return it->second;
}

// 根据缓存的符号表达式获取z3表达式,如果没有缓存则计算并缓存
// 对不同类型的表达式进行分发
z3::expr SymbolManager::getZ3Expr(const SymExprPtr& expr) {

    if (expr->getKind() == SymExpr::Kind::Const) {
        return getStaticNum(
            std::static_pointer_cast<ConstSymExpr>(expr)->getValue());
    }

    auto* org_ptr = expr.get();
    auto it = exprCache_.find(org_ptr);
    if (it == exprCache_.end()) {
        z3::expr z3_expr(ctx);
        switch (expr->getKind()) {
            case SymExpr::Kind::Loc:
            case SymExpr::Kind::Range:
            case SymExpr::Kind::Var: {
                z3_expr = getZ3(std::static_pointer_cast<VarSymExpr>(expr));
                break;
            }
            case SymExpr::Kind::Binary: {
                z3_expr = getZ3(std::static_pointer_cast<BinarySymExpr>(expr));
                break;
            }
            case SymExpr::Kind::Compare: {
                z3_expr = getZ3(std::static_pointer_cast<CompareSymExpr>(expr));
                break;
            }
            default:
                ASSERT(0, "Unsupported SymExpr kind");
        }
        z3_expr = z3_expr.simplify();
        exprCache_.insert({org_ptr, z3_expr});
        return z3_expr;
    }
    return it->second;
}

z3::expr SymbolManager::getZ3(const VarSymExprPtr&) {
    std::string name = "var" + std::to_string(unique_var_id++);
    z3::expr var = ctx.int_const(name.c_str());
    return var;
}

z3::expr SymbolManager::getZ3(const BinarySymExprPtr& expr) {
    z3::expr left_expr = getZ3Expr(expr->getLhs());
    z3::expr right_expr = getZ3Expr(expr->getRhs());
    switch (expr->getOp()) {
        case BinarySymExpr::Op::Add:
            return left_expr + right_expr;
        case BinarySymExpr::Op::Sub:
            return left_expr - right_expr;
        case BinarySymExpr::Op::Mul:
            return left_expr * right_expr;
        case BinarySymExpr::Op::Div:
            return left_expr / right_expr;
        default:
            ASSERT(0, "Unsupported BinarySymExpr kind");
    }
}

z3::expr SymbolManager::getZ3(const CompareSymExprPtr& expr) {
    z3::expr left_expr = getZ3Expr(expr->getLhs());
    z3::expr right_expr = getZ3Expr(expr->getRhs());
    switch (expr->getOp()) {
        case CompareSymExpr::Op::Eq:
            return left_expr == right_expr;
        case CompareSymExpr::Op::Ne:
            return left_expr != right_expr;
        case CompareSymExpr::Op::Lt:
            return left_expr < right_expr;
        case CompareSymExpr::Op::Le:
            return left_expr <= right_expr;
        case CompareSymExpr::Op::Gt:
            return left_expr > right_expr;
        case CompareSymExpr::Op::Ge:
            return left_expr >= right_expr;
        default:
            ASSERT(0, "Unsupported CompareSymExpr kind");
    }
}

bool SymbolManager::CheckFeasible(PathConstraints& pathConstraints) {
    solver.push();
    for (auto& constraint : pathConstraints.GetConstraints()) {
        z3::expr z3_expr = getZ3Expr(constraint);
        solver.add(z3_expr);
    }
    z3::check_result result = solver.check();
    solver.pop();
    return result == z3::check_result::sat;
}
bool SymbolManager::CheckFeasible(PathConstraints& pathConstraints,
                                  const SymExprPtr& expr) {
    solver.push();
    for (auto& constraint : pathConstraints.GetConstraints()) {
        z3::expr z3_expr = getZ3Expr(constraint);
        solver.add(z3_expr);
    }
    z3::expr z3_expr = getZ3Expr(expr);
    solver.add(z3_expr);
    z3::check_result result = solver.check();
    solver.pop();
    return result == z3::check_result::sat;
}