#pragma once

#include <llvm/ADT/DenseMap.h>
#include <map>
#include "SymExpr.h"
#include "def.h"
#include "z3++.h"

// 全局共用一个z3::context
class Z3Context {
   public:
    static z3::context& getContext() {
        static z3::context ctx;
        return ctx;
    }

    Z3Context(const Z3Context&) = delete;
    Z3Context& operator=(const Z3Context&) = delete;
    Z3Context(Z3Context&&) = delete;
    Z3Context& operator=(Z3Context&&) = delete;

   private:
    Z3Context() = default;
};
// 快速访问z3::context
#define CTX() Z3Context::getContext()

// 全局的Symexpr -> z3::expr的缓存，管理所有表达式到其应的z3表达式的映射关系
// 采用全局单例，避免多次映射表建立的开销
class SymbolCache {
   public:
    static SymbolCache& getInstance() {
        static SymbolCache instance;
        return instance;
    }

    SymbolCache(const SymbolCache&) = delete;
    SymbolCache& operator=(const SymbolCache&) = delete;
    SymbolCache(SymbolCache&&) = delete;
    SymbolCache& operator=(SymbolCache&&) = delete;

    z3::expr getZ3Expr(const SymExprPtr& expr);
    z3::expr getStaticNum(ConstType value);

   private:
    // 全局公用一个z3::context
    SymbolCache() : ctx_(Z3Context::getContext()) {}
    z3::context& ctx_;
    std::map<int, z3::expr> exprCache_;  // 用id作为key
    llvm::DenseMap<ConstType, z3::expr> constCache_;

    z3::expr getZ3(const VarSymExprPtr& expr);
    z3::expr getZ3(const BinarySymExprPtr& expr);
    z3::expr getZ3(const CompareSymExprPtr& expr);
    z3::expr getZ3(const RangeSymExprPtr& expr);
    z3::expr getZ3(const LocSymExprPtr& expr);
};
// 快速访问符号缓存
#define SYMCACHE() SymbolCache::getInstance()

// 状态私有的求解器，应该包含了状态所有的条件路径
class Solver {
   public:
    Solver() : ctx_(Z3Context::getContext()), solver_(ctx_) {}

    void add(const z3::expr& expr) { solver_.add(expr); }
    void add(const SymExprPtr& expr) {
        solver_.add(SYMCACHE().getZ3Expr(expr));
    }

    bool checkFeasible() { return solver_.check() == z3::check_result::sat; }
    bool checkFeasible(const z3::expr& expr) {
        solver_.push();
        solver_.add(expr);
        z3::check_result result = solver_.check();
        solver_.pop();
        return result == z3::check_result::sat;
    }
    void clear() { solver_.reset(); }

   private:
    z3::context& ctx_;
    z3::solver solver_;
};