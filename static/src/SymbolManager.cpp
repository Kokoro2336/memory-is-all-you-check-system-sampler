#include "SymbolManager.h"
#include <memory>
#include "debug.h"

// 所有相同常数共用一个z3表达式
z3::expr SymbolManager::getStaticNum(ConstType value) {
    auto it = constCache.find(value);
    if (it == constCache.end()) {
        z3::expr z3_expr = ctx.int_val(value);
        constCache.insert({value, z3_expr});
        return z3_expr;
    }
    return it->second;
}

// 根据缓存的符号表达式获取z3表达式,如果没有缓存则计算并缓存
z3::expr SymbolManager::getZ3Expr(const SymExprPtr& expr) {
    if (expr->getKind() == SymExpr::Kind::Const) {
        // 使用static_cast来转换为ConstSymExprPtr
        return getStaticNum(
            std::static_pointer_cast<ConstSymExpr>(expr)->getValue());
    }
    auto id = expr->getId();
    auto it = exprCache.find(id);
    if (it == exprCache.end()) {
        z3::expr z3_expr = expr->getZ3Expr(*this).simplify();
        exprCache.insert({id, z3_expr});
        return z3_expr;
    }
    return it->second;
}

//
std::optional<z3::expr> SymbolManager::getZ3Expr(IdType id) {
    auto it = exprCache.find(id);
    if (it == exprCache.end()) {
        return std::nullopt;
    }
    return it->second;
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