#pragma once

#include <memory>
#include <unordered_map>
#include "SymExpr.h"
#include "def.h"

// 抽象工厂类
class SymExprFactory {
   public:
    // 创建符号表达式 - 使用常量引用参数
    virtual SymExprPtr createConst(ConstType value) = 0;
    virtual SymExprPtr createVar(const std::string& name) = 0;
    virtual SymExprPtr createBinary(const SymExprPtr& lhs,
                                    const SymExprPtr& rhs,
                                    BinarySymExpr::Op op) = 0;
    virtual SymExprPtr createCompare(const CompareSymExprPtr& cond,
                                     bool isTrue) = 0;
    virtual SymExprPtr createCompare(const SymExprPtr& lhs,
                                     const SymExprPtr& rhs,
                                     CompareSymExpr::Op op) = 0;
    virtual SymExprPtr createRange(const SymExprPtr& lhs,
                                   const SymExprPtr& rhs) = 0;
    virtual SymExprPtr createLoc(const MemoryRegionPtr& region) = 0;
};

using SymExprFactoryPtr = std::shared_ptr<SymExprFactory>;

// 默认工厂类
class DefaultSymExprFactory : public SymExprFactory {
   public:
    SymExprPtr createConst(ConstType value) override {
        return std::make_shared<ConstSymExpr>(value);
    }

    SymExprPtr createVar(const std::string& name) override {
        return std::make_shared<VarSymExpr>(name);
    }

    SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                            BinarySymExpr::Op op) override {
        return std::make_shared<BinarySymExpr>(op, lhs, rhs);
    }

    SymExprPtr createCompare(const CompareSymExprPtr& cond,
                             bool isTrue) override {
        return createCompare(cond, createConst(static_cast<ConstType>(isTrue)),
                             CompareSymExpr::Op::Eq);
    }

    SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                             CompareSymExpr::Op op) override {
        return std::make_shared<CompareSymExpr>(op, lhs, rhs);
    }

    SymExprPtr createRange(const SymExprPtr& lhs,
                           const SymExprPtr& rhs) override {
        return std::make_shared<RangeSymExpr>(lhs, rhs);
    }

    SymExprPtr createLoc(const MemoryRegionPtr& region) override {
        return std::make_shared<LocSymExpr>(region);
    }
};

// 拥有化简机制的工厂类
class SimplifySymExprFactory : public SymExprFactory {
   public:
    SymExprPtr createConst(ConstType value) override {
        if (constCache_.find(value) == constCache_.end()) {
            constCache_[value] = std::make_shared<ConstSymExpr>(value);
        }
        return constCache_[value];
    }

    SymExprPtr createVar(const std::string& name) override {
        return std::make_shared<VarSymExpr>(name);
    }

    SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                            BinarySymExpr::Op op) override;

    SymExprPtr createCompare(const CompareSymExprPtr& cond,
                             bool isTrue) override {
        return createCompare(cond, createConst(static_cast<ConstType>(isTrue)),
                             CompareSymExpr::Op::Eq);
    }

    SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                             CompareSymExpr::Op op) override {
        return std::make_shared<CompareSymExpr>(op, lhs, rhs);
    }

    SymExprPtr createRange(const SymExprPtr& lhs,
                           const SymExprPtr& rhs) override {
        return std::make_shared<RangeSymExpr>(lhs, rhs);
    }

    SymExprPtr createLoc(const MemoryRegionPtr& region) override {
        return std::make_shared<LocSymExpr>(region);
    }

   private:
    std::unordered_map<ConstType, ConstSymExprPtr> constCache_;
};