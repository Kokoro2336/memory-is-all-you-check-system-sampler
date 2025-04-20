#pragma once

#include "SymExpr.h"

// 抽象工厂类
class SymExprFactory {
   public:
    // 创建符号表达式
    virtual ConstSymExprPtr createConst(ConstType value) = 0;
    virtual VarSymExprPtr createVar(std::string name) = 0;
    virtual BinarySymExprPtr createBinary(SymExprPtr lhs, SymExprPtr rhs,
                                          BinarySymExpr::Op op) = 0;
    virtual CompareSymExprPtr createCompare(SymExprPtr lhs, SymExprPtr rhs,
                                            CompareSymExpr::Op op) = 0;
    virtual RangeSymExprPtr createRange(SymExprPtr lhs, SymExprPtr rhs) = 0;
    virtual LocSymExprPtr createLoc(MemoryRegionPtr) = 0;
};

using SymExprFactoryPtr = std::shared_ptr<SymExprFactory>;

// 默认工厂类
class DefaultSymExprFactory : public SymExprFactory {
   public:
    ConstSymExprPtr createConst(ConstType value) override {
        return std::make_shared<ConstSymExpr>(value);
    }
    VarSymExprPtr createVar(std::string name) override {
        return std::make_shared<VarSymExpr>(std::move(name));
    }
    BinarySymExprPtr createBinary(SymExprPtr lhs, SymExprPtr rhs,
                                  BinarySymExpr::Op op) override {
        return std::make_shared<BinarySymExpr>(op, std::move(lhs),
                                               std::move(rhs));
    }
    CompareSymExprPtr createCompare(SymExprPtr lhs, SymExprPtr rhs,
                                    CompareSymExpr::Op op) override {
        return std::make_shared<CompareSymExpr>(op, std::move(lhs),
                                                std::move(rhs));
    }
    RangeSymExprPtr createRange(SymExprPtr lhs, SymExprPtr rhs) override {
        return std::make_shared<RangeSymExpr>(std::move(lhs), std::move(rhs));
    }
    LocSymExprPtr createLoc(MemoryRegionPtr region) override {
        return std::make_shared<LocSymExpr>(std::move(region));
    }
};