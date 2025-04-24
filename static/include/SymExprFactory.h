#pragma once

#include <algorithm>
#include <memory>
#include "SymExpr.h"
#include "def.h"

// 抽象工厂类
class SymExprFactory {
   public:
    // 创建符号表达式 - 使用常量引用参数
    virtual ConstSymExprPtr createConst(ConstType value) = 0;
    virtual VarSymExprPtr createVar(const std::string& name) = 0;
    virtual BinarySymExprPtr createBinary(const SymExprPtr& lhs,
                                          const SymExprPtr& rhs,
                                          BinarySymExpr::Op op) = 0;
    virtual CompareSymExprPtr createCompare(const CompareSymExprPtr& cond,
                                            bool isTrue) = 0;
    virtual CompareSymExprPtr createCompare(const SymExprPtr& lhs,
                                            const SymExprPtr& rhs,
                                            CompareSymExpr::Op op) = 0;
    virtual RangeSymExprPtr createRange(const SymExprPtr& lhs,
                                        const SymExprPtr& rhs) = 0;
    virtual LocSymExprPtr createLoc(const MemoryRegionPtr& region) = 0;
};

using SymExprFactoryPtr = std::shared_ptr<SymExprFactory>;

// 默认工厂类
class DefaultSymExprFactory : public SymExprFactory {
   public:
    ConstSymExprPtr createConst(ConstType value) override {
        return std::make_shared<ConstSymExpr>(value);
    }

    VarSymExprPtr createVar(const std::string& name) override {
        return std::make_shared<VarSymExpr>(name);
    }

    BinarySymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                                  BinarySymExpr::Op op) override {
        return std::make_shared<BinarySymExpr>(op, lhs, rhs);
    }

    CompareSymExprPtr createCompare(const CompareSymExprPtr& cond,
                                    bool isTrue) override {
        return createCompare(cond, createConst(static_cast<ConstType>(isTrue)),
                             CompareSymExpr::Op::Eq);
    }

    CompareSymExprPtr createCompare(const SymExprPtr& lhs,
                                    const SymExprPtr& rhs,
                                    CompareSymExpr::Op op) override {
        return std::make_shared<CompareSymExpr>(op, lhs, rhs);
    }

    RangeSymExprPtr createRange(const SymExprPtr& lhs,
                                const SymExprPtr& rhs) override {
        return std::make_shared<RangeSymExpr>(lhs, rhs);
    }

    LocSymExprPtr createLoc(const MemoryRegionPtr& region) override {
        return std::make_shared<LocSymExpr>(region);
    }
};