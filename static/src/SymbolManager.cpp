#include "SymbolManager.h"
#include <memory>

#include "Log.h"
#include "MemoryRegion.h"
#include "SymExpr.h"

namespace {
int64_t unique_var_id = 0;
}

// 所有相同常数共用一个z3表达式
z3::expr SymbolCache::getStaticNum(ConstType value) {
    auto it = constCache_.find(value);
    if (it == constCache_.end()) {
        z3::expr z3_expr = ctx_.int_val(value);
        constCache_.insert({value, z3_expr});
        return z3_expr;
    }
    return it->second;
}

// 根据缓存的符号表达式获取z3表达式,如果没有缓存则计算并缓存
// 对不同类型的表达式进行分发
z3::expr SymbolCache::getZ3Expr(const SymExprPtr& expr) {

    if (expr->getKind() == SymExpr::Kind::Const) {
        return getStaticNum(
            std::static_pointer_cast<ConstSymExpr>(expr)->getValue());
    }
    auto id = expr->getId();
    auto it = exprCache_.find(id);
    if (it == exprCache_.end()) {
        z3::expr z3_expr(ctx_);
        switch (expr->getKind()) {
            case SymExpr::Kind::Loc: {
                z3_expr = getZ3(std::static_pointer_cast<LocSymExpr>(expr));
                break;
            }
            case SymExpr::Kind::Range: {
                z3_expr = getZ3(std::static_pointer_cast<RangeSymExpr>(expr));
                break;
            }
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
                LOG_ERROR("Unsupported SymExpr kind");
                return z3::expr(ctx_);
        }
        z3_expr = z3_expr.simplify();
        exprCache_.insert({id, z3_expr});
        return z3_expr;
    }
    return it->second;
}

z3::expr SymbolCache::getZ3(const VarSymExprPtr&) {
    std::string name = "var" + std::to_string(unique_var_id++);
    z3::expr var = ctx_.int_const(name.c_str());
    return var;
}

z3::expr SymbolCache::getZ3(const RangeSymExprPtr&) {
    std::string name = "var" + std::to_string(unique_var_id++);
    z3::expr var = ctx_.int_const(name.c_str());
    return var;
}

z3::expr SymbolCache::getZ3(const BinarySymExprPtr& expr) {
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
            LOG_ERROR("Unsupported BinarySymExpr kind");
            return z3::expr(ctx_);
    }
}

z3::expr SymbolCache::getZ3(const CompareSymExprPtr& expr) {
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
            LOG_ERROR("Unsupported CompareSymExpr kind");
            return z3::expr(ctx_);
    }
}

z3::expr SymbolCache::getZ3(const LocSymExprPtr& expr) {
    if (expr->isNull()) {
        return getStaticNum(0);  // 如果是null，返回0
    }
    return getStaticNum(expr->getRegion()->id);
}