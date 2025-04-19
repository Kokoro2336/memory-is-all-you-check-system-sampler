#pragma once

#include <memory>
#include <string>
#include <utility>
#include "def.h"
#include "z3++.h"

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;
class SymbolManager;
// 符号表达式的基类
class SymExpr {
   public:
    using SymExprPtr = std::shared_ptr<SymExpr>;
    enum class Kind { Const, Var, Binary, Compare, Loc, Range };

    virtual ~SymExpr() = default;
    virtual Kind getKind() const = 0;
    virtual z3::expr getZ3Expr(SymbolManager& SM) const;
    SymExpr();

    IdType getId() const { return id_; }
    IdType id_;
};

// 编译期常量表达式
class ConstSymExpr : public SymExpr {
   public:
    using ConstSymExprPtr = std::shared_ptr<ConstSymExpr>;

    z3::expr getZ3Expr(SymbolManager& SM) const override;

    explicit ConstSymExpr(ConstType value) : value_(value) {}
    Kind getKind() const override { return Kind::Const; }

    bool operator==(const ConstSymExpr& other) const {
        return value_ == other.value_;
    }
    bool operator!=(const ConstSymExpr& other) const {
        return value_ != other.value_;
    }
    bool operator<(const ConstSymExpr& other) const {
        return value_ < other.value_;
    }
    bool operator<=(const ConstSymExpr& other) const {
        return value_ <= other.value_;
    }

    ConstType value_;
};

// 变量表达式
class VarSymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    explicit VarSymExpr(std::string name) : name_(std::move(name)) {}
    Kind getKind() const override { return Kind::Var; }

    std::string name_;
};

// 二元运算符表达式
class BinarySymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    enum class Op { Add, Sub, Mul, Div };
    BinarySymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(std::move(lhs)), rhs_(std::move(rhs)) {}
    Kind getKind() const override { return Kind::Binary; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};

// 比较表达式
class CompareSymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    enum class Op { Eq, Ne, Gt, Ge, Lt, Le };
    CompareSymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(std::move(lhs)), rhs_(std::move(rhs)) {}
    Kind getKind() const override { return Kind::Compare; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};

// 范围表达式
class RangeSymExpr : public VarSymExpr {
   public:
    RangeSymExpr(std::string name, SymExprPtr low, SymExprPtr high)
        : VarSymExpr(std::move(name)),
          low_(std::move(low)),
          high_(std::move(high)) {}

    Kind getKind() const override { return Kind::Range; }

    z3::expr getZ3Expr(SymbolManager& SM) const override;
    z3::expr getRangeConstraint(SymbolManager& SM) const;

    SymExprPtr low_;
    SymExprPtr high_;
};

// 指针表达式
class LocSymExpr : public VarSymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    LocSymExpr(std::string name, MemoryRegionPtr region)
        : VarSymExpr(std::move(name)), region_(std::move(region)) {}
    Kind getKind() const override { return Kind::Loc; }

    MemoryRegionPtr region_;
};