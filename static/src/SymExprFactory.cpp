#include "SymExprFactory.h"
#include <memory>

SymExprPtr SimplifySymExprFactory::createBinary(const SymExprPtr& lhs,
                                                const SymExprPtr& rhs,
                                                BinarySymExpr::Op op) {
    // 化简逻辑
    // lhs , rhs 均为常量
    if (lhs->isConst() && rhs->isConst()) {
        int lhv = std::static_pointer_cast<ConstSymExpr>(lhs)->getValue();
        int rhv = std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        switch (op) {
            case BinarySymExpr::Op::Add:
                return createConst(lhv + rhv);
            case BinarySymExpr::Op::Sub:
                return createConst(lhv - rhv);
            case BinarySymExpr::Op::Mul:
                return createConst(lhv * rhv);
            case BinarySymExpr::Op::Div:
                if (rhv == 0) {
                    return createConst(0);  // 除数为0，返回0
                }
                return createConst(lhv / rhv);
            default:
                break;
        }
    }
    return std::make_shared<BinarySymExpr>(op, lhs, rhs);
}
