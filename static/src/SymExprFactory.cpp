#include "SymExprFactory.h"
#include <memory>
#include "Def.h"
#include "SymExpr.h"

namespace {
/*
    * 化简二元算数表达式
    * 1. 常量折叠：如果两个都是常量，则直接计算结果
    * 2. 常量吸收：如 a + 0 = a, a * 1 = a, a * 0 = 0 ... 
    * 3. 顺序性：未知值放在左表达式，常量放在右表达式
    * 4. 常量化简：如果 lhs = [Binary] (val + 1) , rhs = [Const] 1,则返回[Binary] (val + 2)
*/

inline ConstType TwoConst(ConstType lhs, ConstType rhs, BinarySymExpr::Op op) {
    switch (op) {
        case BinarySymExpr::Op::Add:
            return lhs + rhs;
        case BinarySymExpr::Op::Sub:
            return lhs - rhs;
        case BinarySymExpr::Op::Mul:
            return lhs * rhs;
        case BinarySymExpr::Op::Div:
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return 0;
            }
            return lhs / rhs;
        default:
            return 0;
    }
}

inline SymExprPtr OneConst(const SymExprPtr& lhs, ConstType rhs,
                           BinarySymExpr::Op op) {
    // 首先检查 lhs 是否为BinarySymExpr,以及是否能合并其右表达式
    SymExprPtr new_lhs = lhs;
    if (lhs->getKind() == SymExpr::Kind::Binary) {
        auto binary_expr = std::static_pointer_cast<BinarySymExpr>(lhs);
        if (binary_expr->getRhs()->getKind() == SymExpr::Kind::Const) {
            // 合并lhs的rhs与rhs
            ConstType new_rhs_value = TwoConst(
                std::static_pointer_cast<ConstSymExpr>(binary_expr->getRhs())
                    ->getValue(),
                rhs, op);
            new_lhs = binary_expr->getLhs();
            rhs = new_rhs_value;
            // 若lhs的lhs仍然是BinarySymExpr,则由于化简规则的存在，其一定不可能为 Val + Const的形式(否则会与lhs的rhs合并)
            // 因此，这里合并了常量后可以不必递归化简，直接进行下一步即可
        }
    }
    // 检查吸收性
    switch (op) {
        case BinarySymExpr::Op::Add:
        case BinarySymExpr::Op::Sub: {
            if (rhs == 0) {
                return new_lhs;  // a - 0 = a
            }
            break;
        }
        case BinarySymExpr::Op::Mul: {
            if (rhs == 1) {
                return new_lhs;  // a * 1 = a
            }
            if (rhs == 0) {
                return SymExprFactory::getInstance().createConst(
                    0);  // a * 0 = 0
            }
            break;
        }
        case BinarySymExpr::Op::Div: {
            if (rhs == 1) {
                return new_lhs;  // a / 1 = a
            }
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return SymExprFactory::createVar("Unknown");
            }
            break;
        }
        default:
            break;
    }
    // 如果没有常量折叠或吸收，返回新的二元表达式
    return std::make_shared<BinarySymExpr>(
        op, new_lhs, SymExprFactory::getInstance().createConst(rhs));
}

SymExprPtr BinarySimplify(const SymExprPtr& lhs, const SymExprPtr& rhs,
                          BinarySymExpr::Op op) {
    int const_count = 0;
    SymExprPtr new_lhs = nullptr;
    SymExprPtr new_rhs = nullptr;
    ConstType const_value_1 = 0;
    ConstType const_value_2 = 0;

    if (lhs->getKind() == SymExpr::Kind::Const) {
        const_count++;
        const_value_1 = std::static_pointer_cast<ConstSymExpr>(lhs)->getValue();
    } else {
        new_lhs = lhs;
    }

    if (rhs->getKind() == SymExpr::Kind::Const) {
        const_count++;
        if (const_count == 1) {
            const_value_1 =
                std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        } else {
            const_value_2 =
                std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        }
    } else {
        if (!new_lhs) {
            new_lhs = rhs;  // 如果 lhs 不是常量，则将 rhs 赋给 new_lhs
        } else {
            new_rhs = rhs;  // 否则将 rhs 赋给 new_rhs
        }
    }

    switch (const_count) {
        case 2:
            // 常量折叠
            return SymExprFactory::getInstance().createConst(
                TwoConst(const_value_1, const_value_2, op));
        case 1:
            // 一个常量，另一个是表达式
            return OneConst(new_lhs, const_value_1, op);
        case 0:  // 两个都是变量，不执行更多的操作了(减少复杂度)
            return std::make_shared<BinarySymExpr>(op, new_lhs, new_rhs);
        default:
            return nullptr;  // 不应该到达这里
    }
}
}  // namespace

SymExprPtr SymExprFactory::createBinary(const SymExprPtr& lhs,
                                        const SymExprPtr& rhs,
                                        BinarySymExpr::Op op) {
    return BinarySimplify(lhs, rhs, op);
}
