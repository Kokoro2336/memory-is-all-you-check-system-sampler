#pragma once

#include <llvm/ADT/DenseMap.h>
#include <llvm/IR/Value.h>
#include <memory>
#include <unordered_map>
#include "Def.h"
#include "SymExpr.h"

namespace std {
template <>
struct hash<std::tuple<BinarySymExprOp, unsigned int, unsigned int>> {
    size_t operator()(const std::tuple<BinarySymExprOp, unsigned int,
                                       unsigned int>& key) const {
        size_t h1 = std::hash<BinarySymExprOp>{}(std::get<0>(key));
        size_t h2 = std::hash<unsigned int>{}(std::get<1>(key));
        size_t h3 = std::hash<unsigned int>{}(std::get<2>(key));
        // 简单组合哈希
        return h1 ^ (h2 << 1) ^ (h3 << 2);
    }
};
template <>
struct hash<std::tuple<CompareSymExprOp, unsigned int, unsigned int>> {
    size_t operator()(const std::tuple<CompareSymExprOp, unsigned int,
                                       unsigned int>& key) const {
        size_t h1 = std::hash<CompareSymExprOp>{}(std::get<0>(key));
        size_t h2 = std::hash<unsigned int>{}(std::get<1>(key));
        size_t h3 = std::hash<unsigned int>{}(std::get<2>(key));
        // 简单组合哈希
        return h1 ^ (h2 << 1) ^ (h3 << 2);
    }
};

template <>
struct hash<std::pair<UnarySymExprOp, unsigned int>> {
    size_t operator()(
        const std::pair<UnarySymExprOp, unsigned int>& key) const {
        size_t h1 = std::hash<UnarySymExprOp>{}(key.first);
        size_t h2 = std::hash<unsigned int>{}(key.second);
        // 简单组合哈希
        return h1 ^ (h2 << 1);
    }
};

template <>
struct hash<std::pair<MemoryRegion*, LocSymExpr::State>> {
    size_t operator()(
        const std::pair<MemoryRegion*, LocSymExpr::State>& key) const {
        size_t h1 = std::hash<MemoryRegion*>{}(key.first);
        size_t h2 = std::hash<LocSymExpr::State>{}(key.second);
        return h1 ^ (h2 << 1);
    }
};

}  // namespace std

// 全局单例的工厂类，拥有缓存与化简功能
class SymExprManager {
   public:
    static SymExprManager& getInstance() {
        static SymExprManager instance;
        return instance;
    }
    SymExprManager(const SymExprManager&) = delete;
    SymExprManager& operator=(const SymExprManager&) = delete;
    SymExprManager(SymExprManager&&) = delete;
    SymExprManager& operator=(SymExprManager&&) = delete;

    // 创建常量表达式
    SymExprPtr createConst(ConstType key) {
        auto it = constCache_.find(key);
        if (it != constCache_.end())
            return it->second;
        auto expr = std::make_shared<ConstSymExpr>(key);
        constCache_[key] = expr;
        return expr;
    }

    // 创建变量表达式
    static SymExprPtr createVar(const llvm::Value* value) {
        auto expr = std::make_shared<VarSymExpr>(value);
        return expr;
    }

    // 化简并缓存二元表达式
    SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                            BinarySymExpr::Op op);

    // 创建比较表达式
    SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                             CompareSymExpr::Op op) {
        CompareKey key(op, lhs->getId(), rhs->getId());
        auto it = compareCache_.find(key);
        if (it != compareCache_.end())
            return it->second;
        auto expr = std::make_shared<CompareSymExpr>(lhs, rhs, op);
        compareCache_[key] = expr;
        return expr;
    }

    // 创建比较表达式（用于条件判断）
    SymExprPtr createCompare(const CompareSymExprPtr& cond, bool isTrue) {
        return isTrue ? cond : createUnary(cond, UnarySymExpr::Op::Not);
    }

    // 创建单目运算符表达式
    SymExprPtr createUnary(const SymExprPtr& expr, UnarySymExprOp op) {
        UnaryKey key(op, expr->getId());
        auto it = unaryCache_.find(key);
        if (it != unaryCache_.end())
            return it->second;
        auto unary_expr = std::make_shared<UnarySymExpr>(op, expr);
        unaryCache_[key] = unary_expr;
        return unary_expr;
    }

    // 根据地址创建指针表达式
    LocSymExprPtr createLoc(
        const MemoryRegionPtr& region,
        LocSymExpr::State state = LocSymExpr::State::CONFIRMED) {
        if (!region || state == LocSymExpr::State::ISNULL) {
            // 返回空指针
            return nullLocExpr_;
        }
        auto key = std::make_pair(region.get(), state);
        auto it = locCache_.find(key);
        if (it != locCache_.end())
            return it->second;
        auto expr = std::make_shared<LocSymExpr>(region, state);
        locCache_[key] = expr;
        return expr;
    }
    // 根据另一个LocSymExpr创建新的LocSymExpr(用于改变指针状态，例如确定指针非空or空)
    LocSymExprPtr createLoc(
        const LocSymExprPtr& other,
        LocSymExpr::State new_state = LocSymExpr::State::CONFIRMED) {

        // 如果原始就是空指针，不管怎么样都返回空指针
        if (!other || other->IsNull()) {
            return nullLocExpr_;
        }
        // 如果状态变化了，创建一个新的LocSymExpr
        auto key = std::make_pair(other->getRegion().get(), new_state);
        auto it = locCache_.find(key);
        if (it != locCache_.end())
            return it->second;
        auto expr = std::make_shared<LocSymExpr>(*other, new_state);
        locCache_[key] = expr;
        return expr;
    }
    LocSymExprPtr getNullLocExpr() const { return nullLocExpr_; }

   private:
    using BinaryKey = std::tuple<BinarySymExpr::Op, IdType, IdType>;
    using CompareKey = std::tuple<CompareSymExpr::Op, IdType, IdType>;
    using UnaryKey = std::pair<UnarySymExprOp, IdType>;
    using LocKey = std::pair<MemoryRegion*, LocSymExpr::State>;

    // 传入不能化简的lhs和rhs，缓存或拿取BinarySym
    SymExprPtr getBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                         BinarySymExpr::Op op) {
        BinaryKey key(op, lhs->getId(), rhs->getId());
        auto it = binaryCache_.find(key);
        if (it != binaryCache_.end())
            return it->second;
        // 如果没有找到，创建一个新的BinarySymExpr
        auto expr = std::make_shared<BinarySymExpr>(lhs, rhs, op);
        binaryCache_[key] = expr;
        return expr;
    }
    // 化简辅助函数
    static ConstType BinTwoConst(ConstType lhs, ConstType rhs,
                                 BinarySymExpr::Op op);
    SymExprPtr BinOneConst(const SymExprPtr& lhs, ConstType rhs,
                           BinarySymExpr::Op op);
    SymExprPtr BinNoConst(const SymExprPtr& lhs, const SymExprPtr& rhs,
                          BinarySymExpr::Op op);

    SymExprManager() {}
    std::unordered_map<ConstType, SymExprPtr> constCache_;
    std::unordered_map<BinaryKey, SymExprPtr> binaryCache_;
    std::unordered_map<CompareKey, SymExprPtr> compareCache_;
    std::unordered_map<LocKey, LocSymExprPtr> locCache_;
    std::unordered_map<UnaryKey, SymExprPtr> unaryCache_;
    std::shared_ptr<LocSymExpr> nullLocExpr_ =
        std::make_shared<LocSymExpr>(nullptr, LocSymExpr::State::ISNULL);
};
#define SYM_EXPR_MANAGER SymExprManager::getInstance()

// 辅助函数
inline SymExprPtr createConst(ConstType key) {
    return SYM_EXPR_MANAGER.createConst(key);
}
inline SymExprPtr createVar(const llvm::Value* value) {
    return SYM_EXPR_MANAGER.createVar(value);
}
inline SymExprPtr createBinary(const SymExprPtr& lhs, const SymExprPtr& rhs,
                               BinarySymExpr::Op op) {
    return SYM_EXPR_MANAGER.createBinary(lhs, rhs, op);
}
inline SymExprPtr createCompare(const SymExprPtr& lhs, const SymExprPtr& rhs,
                                CompareSymExpr::Op op) {
    return SYM_EXPR_MANAGER.createCompare(lhs, rhs, op);
}
inline SymExprPtr createCompare(const CompareSymExprPtr& cond, bool isTrue) {
    return SYM_EXPR_MANAGER.createCompare(cond, isTrue);
}
inline SymExprPtr createLoc(
    const MemoryRegionPtr& region,
    LocSymExpr::State state = LocSymExpr::State::CONFIRMED) {
    return SYM_EXPR_MANAGER.createLoc(region, state);
}
inline LocSymExprPtr createLoc(
    const LocSymExprPtr& other,
    LocSymExpr::State new_state = LocSymExpr::State::CONFIRMED) {
    return SYM_EXPR_MANAGER.createLoc(other, new_state);
}
inline LocSymExprPtr getNullLocExpr() {
    return SYM_EXPR_MANAGER.getNullLocExpr();
}
inline SymExprPtr createUnary(const SymExprPtr& expr, UnarySymExprOp op) {
    return SYM_EXPR_MANAGER.createUnary(expr, op);
}
