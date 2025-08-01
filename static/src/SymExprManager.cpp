#include "SymExprManager.h"
#include <memory>
#include "Def.h"
#include "SymExpr.h"

inline ConstType SymExprManager::BinTwoConst(ConstType lhs, ConstType rhs,
                                             BinarySymExpr::Op op) {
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
        case BinarySymExpr::Op::And:
            return lhs & rhs;
        case BinarySymExpr::Op::Or:
            return lhs | rhs;
        case BinarySymExpr::Op::Xor:
            return lhs ^ rhs;
        case BinarySymExpr::Op::Shl:
            return lhs << rhs;
        case BinarySymExpr::Op::AShr:
        case BinarySymExpr::Op::LShr:
            return lhs >> rhs;
        case BinarySymExpr::Op::Mod:
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return 0;
            }
            return lhs % rhs;
        default:
            return 0;
    }
}

SymExprPtr SymExprManager::BinOneConst(const SymExprPtr& lhs, ConstType rhs,
                                       BinarySymExpr::Op op) {
    // 首先检查 lhs 是否为BinarySymExpr,以及是否能合并其右表达式
    SymExprPtr new_lhs = lhs;
    ConstType new_rhs = rhs;
    if (lhs->getKind() == SymExpr::Kind::Binary) {
        auto binary_expr = std::static_pointer_cast<BinarySymExpr>(lhs);
        if (binary_expr->getRhs()->getKind() == SymExpr::Kind::Const) {
            auto bin_op = binary_expr->getOp();
            auto bin_rhs =
                std::static_pointer_cast<ConstSymExpr>(binary_expr->getRhs())
                    ->getValue();
            // 目前只考虑相同操作符合并
            if (bin_op == op) {
                switch (op) {
                    case BinarySymExpr::Op::Add:   // a + 1 + 2 = a + 3
                    case BinarySymExpr::Op::Sub:   // a - 1 - 2 = a - 3
                    case BinarySymExpr::Op::Shl:   // a << 1 << 2 = a << 3
                    case BinarySymExpr::Op::LShr:  // a >> 1 >> 2 = a >> 3
                    case BinarySymExpr::Op::AShr:
                        new_rhs += bin_rhs;
                        break;
                    case BinarySymExpr::Op::Mul:  // a * 2 * 3 = a * 6
                    case BinarySymExpr::Op::Div:  // a / 2 / 3 = a / 6
                        new_rhs *= bin_rhs;
                        break;
                    case BinarySymExpr::Op::And:  // a & 1 & 2 = a & (1 & 2)
                        new_rhs &= bin_rhs;
                        break;
                    case BinarySymExpr::Op::Or:  // a | 1 | 2 = a | (1 | 2)
                        new_rhs |= bin_rhs;      // 合并或操作
                        break;
                    case BinarySymExpr::Op::Xor:  // a ^ 1 ^ 2 = a ^ (1 ^ 2)
                        new_rhs ^= bin_rhs;       // 合并异或操作
                        break;
                    default:
                        goto skip;  // 其他操作不处理
                }
                new_lhs = binary_expr->getLhs();  // 更新左表达式
            }
        }
    }
skip:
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
                return createConst(0);  // a * 0 = 0
            }
            break;
        }
        case BinarySymExpr::Op::Div: {
            if (rhs == 1) {
                return new_lhs;  // a / 1 = a
            }
            if (rhs == 0) {
                // 除以零的情况，返回一个未知的表达式
                return nullptr;
            }
            break;
        }
        default:
            break;
    }
    // 如果没有常量折叠或吸收，返回新的二元表达式
    return getBinary(new_lhs, createConst(new_rhs), op);
}

SymExprPtr SymExprManager::BinNoConst(const SymExprPtr& lhs,
                                      const SymExprPtr& rhs,
                                      BinarySymExpr::Op op) {
    // 直接缓存或创建新的二元表达式
    return getBinary(lhs, rhs, op);
}

SymExprPtr SymExprManager::createBinary(const SymExprPtr& lhs,
                                        const SymExprPtr& rhs,
                                        BinarySymExpr::Op op) {
    // 首先尝试化简
    bool lhs_is_const = lhs->getKind() == SymExpr::Kind::Const;
    bool rhs_is_const = rhs->getKind() == SymExpr::Kind::Const;

    if (lhs_is_const && rhs_is_const) {
        // 两个都是常量，直接计算结果
        auto lhs_value =
            std::static_pointer_cast<ConstSymExpr>(lhs)->getValue();
        auto rhs_value =
            std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        auto result_value = BinTwoConst(lhs_value, rhs_value, op);
        return createConst(result_value);
    }
    if (lhs_is_const) {
        // lhs 是常量，rhs 不是
        if (op == BinarySymExpr::Op::Add || op == BinarySymExpr::Op::Mul) {
            // 对于加法和乘法，交换顺序使常量在右边
            return BinOneConst(
                rhs, std::static_pointer_cast<ConstSymExpr>(lhs)->getValue(),
                op);
        }
        // 对于减法和除法，保持 lhs 在左边
        // 直接缓存或创建新的二元表达式
        return getBinary(lhs, rhs, op);
    }
    if (rhs_is_const) {
        // 不需要交换顺序，直接处理
        return BinOneConst(
            lhs, std::static_pointer_cast<ConstSymExpr>(rhs)->getValue(), op);
    }
    // 都不是常量，直接缓存或创建新的二元表达式
    return BinNoConst(lhs, rhs, op);
}
