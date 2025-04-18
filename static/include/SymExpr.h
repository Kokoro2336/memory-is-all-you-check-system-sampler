#pragma once

#include <memory>
#include <string>

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;
// 符号表达式的基类
class SymExpr {
   public:
    using SymExprPtr = std::shared_ptr<SymExpr>;
    enum class Kind { Const, Var, Binary, Compare, Loc, Range };
    virtual ~SymExpr() = default;
    virtual Kind getKind() const = 0;
};

// 编译期常量表达式
class ConstSymExpr : public SymExpr {
   public:
    using ConstType = int64_t;
    ConstSymExpr(ConstType value) : value_(value) {}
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
    VarSymExpr(std::string name) : name_(name) {}
    Kind getKind() const override { return Kind::Var; }

    std::string name_;
};

// 二元运算符表达式
class BinarySymExpr : public SymExpr {
   public:
    enum class Op { Add, Sub, Mul, Div };
    BinarySymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(lhs), rhs_(rhs) {}
    Kind getKind() const override { return Kind::Binary; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};

// 比较表达式
class CompareSymExpr : public SymExpr {
   public:
    enum class Op { Eq, Ne, Gt, Ge, Lt, Le };
    CompareSymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : op_(op), lhs_(lhs), rhs_(rhs) {}
    Kind getKind() const override { return Kind::Compare; }

    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};

// 范围表达式
class RangeExpr : public SymExpr {
   public:
    RangeExpr(SymExprPtr low, SymExprPtr high) : low_(low), high_(high) {}
    Kind getKind() const override { return Kind::Range; }

    SymExprPtr low_;
    SymExprPtr high_;
};

// 指针表达式
class LocExpr : public SymExpr {
   public:
    LocExpr(MemoryRegionPtr region) : region_(region) {}
    Kind getKind() const override { return Kind::Loc; }

    MemoryRegionPtr region_;
};