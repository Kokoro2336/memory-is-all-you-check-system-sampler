#pragma once

#include <memory>
#include <unordered_map>
#include "Def.h"
#include "SymExpr.h"

// 全局单例的工厂类，拥有缓存与化简功能
class SymExprFactory {
   public:
    static SymExprFactory& getInstance() {
        static SymExprFactory instance;
        return instance;
    }
    SymExprFactory(const SymExprFactory&) = delete;
    SymExprFactory& operator=(const SymExprFactory&) = delete;
    SymExprFactory(SymExprFactory&&) = delete;
    SymExprFactory& operator=(SymExprFactory&&) = delete;

    // 创建符号表达式 - 使用常量引用参数
    SymExprPtr createConst(ConstType key) {
        auto it = constCache_.find(key);
        if (it != constCache_.end()) {
            return it->second;  // 如果缓存中存在，直接返回
        }
        SymExprPtr expr = std::make_shared<ConstSymExpr>(key);
        constCache_[key] = expr;  // 缓存新创建的表达式
        return expr;
    }
    static SymExprPtr createVar(const std::string& name) {
        SymExprPtr expr = std::make_shared<VarSymExpr>(name);
        return expr;  // 变量表达式不需要缓存
    }
    static SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                                   BinarySymExpr::Op op);
    static SymExprPtr createCompare(const CompareSymExprPtr& cond,
                                    bool isTrue) {
        return std::make_shared<CompareSymExpr>(
            CompareSymExpr::Op::Eq, cond,
            SymExprFactory::getInstance().createConst(isTrue ? 1 : 0));
    }
    static SymExprPtr createCompare(const SymExprPtr& lhs,
                                    const SymExprPtr& rhs,
                                    CompareSymExpr::Op op) {
        return std::make_shared<CompareSymExpr>(op, lhs, rhs);
    }
    static SymExprPtr createRange(const SymExprPtr& lhs,
                                  const SymExprPtr& rhs) {
        return std::make_shared<RangeSymExpr>(lhs, rhs);
    }
    static SymExprPtr createLoc(
        const MemoryRegionPtr& region,
        LocSymExpr::State state = LocSymExpr::State::CONFIRMED) {
        return std::make_shared<LocSymExpr>(region, state);
    }

   private:
    SymExprFactory() = default;
    std::unordered_map<ConstType, SymExprPtr> constCache_;
};
#define SYM_EXPR_FACTORY SymExprFactory::getInstance()

inline SymExprPtr createConst(ConstType key) {
    return SYM_EXPR_FACTORY.createConst(key);
}