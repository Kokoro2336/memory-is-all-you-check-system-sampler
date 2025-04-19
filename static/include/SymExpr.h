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
    enum class Kind { Const, Var, Binary, Compare, Loc, Range };

    virtual ~SymExpr() = default;
    virtual Kind getKind() const = 0;
    virtual z3::expr getZ3Expr(SymbolManager& SM) const = 0;
    SymExpr();

    IdType getId() const { return id_; }
    IdType id_;
};

using SymExprPtr = std::shared_ptr<SymExpr>;
// 编译期常量表达式
class ConstSymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;

    explicit ConstSymExpr(ConstType value) : value_(value) {}
    ~ConstSymExpr() override = default;
    Kind getKind() const override { return Kind::Const; }
    ConstType getValue() const { return value_; }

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
using ConstSymExprPtr = std::shared_ptr<ConstSymExpr>;

// 变量表达式
class VarSymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    ~VarSymExpr() override = default;
    explicit VarSymExpr(std::string name) : name_(std::move(name)) {}
    Kind getKind() const override { return Kind::Var; }
    std::string getName() const { return name_; }

    std::string name_;
};
using VarSymExprPtr = std::shared_ptr<VarSymExpr>;

// 二元运算符表达式
class BinarySymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    enum class Op { Add, Sub, Mul, Div };
    BinarySymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(std::move(lhs)), rhs_(std::move(rhs)) {}
    ~BinarySymExpr() override = default;
    Kind getKind() const override { return Kind::Binary; }
    Op getOp() const { return op_; }
    SymExprPtr getLhs() const { return lhs_; }
    SymExprPtr getRhs() const { return rhs_; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};
using BinarySymExprPtr = std::shared_ptr<BinarySymExpr>;

// 比较表达式
class CompareSymExpr : public SymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    enum class Op { Eq, Ne, Gt, Ge, Lt, Le };
    CompareSymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(std::move(lhs)), rhs_(std::move(rhs)) {}
    ~CompareSymExpr() override = default;
    Kind getKind() const override { return Kind::Compare; }
    Op getOp() const { return op_; }
    SymExprPtr getLhs() const { return lhs_; }
    SymExprPtr getRhs() const { return rhs_; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};
using CompareSymExprPtr = std::shared_ptr<CompareSymExpr>;

// 范围表达式
class RangeSymExpr : public VarSymExpr {
   public:
    RangeSymExpr(std::string name, SymExprPtr low, SymExprPtr high)
        : VarSymExpr(std::move(name)),
          low_(std::move(low)),
          high_(std::move(high)) {}
    ~RangeSymExpr() override = default;

    Kind getKind() const override { return Kind::Range; }
    SymExprPtr getLow() const { return low_; }
    SymExprPtr getHigh() const { return high_; }

    z3::expr getZ3Expr(SymbolManager& SM) const override;
    z3::expr getRangeConstraint(SymbolManager& SM) const;

    SymExprPtr low_;
    SymExprPtr high_;
};
using RangeSymExprPtr = std::shared_ptr<RangeSymExpr>;

// 指针表达式
class LocSymExpr : public VarSymExpr {
   public:
    z3::expr getZ3Expr(SymbolManager& SM) const override;
    ~LocSymExpr() override = default;
    LocSymExpr(std::string name, MemoryRegionPtr region)
        : VarSymExpr(std::move(name)), region_(std::move(region)) {}
    explicit LocSymExpr(MemoryRegionPtr region)
        : VarSymExpr("Loc"), region_(std::move(region)) {}
    Kind getKind() const override { return Kind::Loc; }
    MemoryRegionPtr getRegion() const { return region_; }

    MemoryRegionPtr region_;
};
using LocSymExprPtr = std::shared_ptr<LocSymExpr>;