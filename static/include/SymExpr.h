#pragma once

#include <memory>
#include <string>
#include <utility>
#include "def.h"

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;
// 符号表达式的基类
class SymExpr {
   public:
    enum class Kind { Const, Var, Binary, Compare, Loc, Range };
    bool unknown;  // 是否是未知的表达式
    SymExpr() : unknown(false) {}
    explicit SymExpr(bool unknown) : unknown(unknown) {}
    virtual std::string KindToString() const = 0;
    virtual std::string toString() const = 0;

    virtual ~SymExpr() = default;
    virtual Kind getKind() const = 0;
};

using SymExprPtr = std::shared_ptr<SymExpr>;
// 编译期常量表达式
class ConstSymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Const;

    explicit ConstSymExpr(ConstType value) : value_(value) {}

    ~ConstSymExpr() override = default;
    Kind getKind() const override { return KindT; }
    ConstType getValue() const { return value_; }
    std::string KindToString() const override { return "Const"; }
    std::string toString() const override {
        return "([Const] val:" + std::to_string(value_) + ")";
    }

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

   private:
    ConstType value_;
};
using ConstSymExprPtr = std::shared_ptr<ConstSymExpr>;

// 变量表达式
class VarSymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Var;

    Kind getKind() const override { return KindT; }
    VarSymExpr() : SymExpr(true) {}
    std::string KindToString() const override { return "Var"; }
    std::string toString() const override {
        return "([Var] name : " + name_ + ")";
    }

    ~VarSymExpr() override = default;
    explicit VarSymExpr(std::string name) : name_(std::move(name)) {}
    std::string getName() const { return name_; }

   private:
    std::string name_;
};
using VarSymExprPtr = std::shared_ptr<VarSymExpr>;

// 二元运算符表达式
class BinarySymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Binary;

    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return "Binary"; }
    std::string toString() const override {
        return "([Binary] " + lhs_->toString() + " " + OptoString() + " " +
               rhs_->toString() + ")";
    }

    enum class Op { Add, Sub, Mul, Div };
    std::string OptoString() const {
        switch (op_) {
            case Op::Add:
                return "+";
            case Op::Sub:
                return "-";
            case Op::Mul:
                return "*";
            case Op::Div:
                return "/";
            default:
                return "Unknown";
        }
    }

    BinarySymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : SymExpr(lhs->unknown || rhs->unknown),
          op_(op),
          lhs_(std::move(lhs)),
          rhs_(std::move(rhs)) {}
    ~BinarySymExpr() override = default;
    Op getOp() const { return op_; }
    SymExprPtr getLhs() const { return lhs_; }
    SymExprPtr getRhs() const { return rhs_; }

   private:
    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};
using BinarySymExprPtr = std::shared_ptr<BinarySymExpr>;

// 比较表达式
class CompareSymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Compare;

    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return "Compare"; }
    std::string toString() const override {
        return "([Compare] " + lhs_->toString() + " " + OptoString() + " " +
               rhs_->toString() + ")";
    }

    enum class Op { Eq, Ne, Gt, Ge, Lt, Le };
    std::string OptoString() const {
        switch (op_) {
            case Op::Eq:
                return "==";
            case Op::Ne:
                return "!=";
            case Op::Gt:
                return ">";
            case Op::Ge:
                return ">=";
            case Op::Lt:
                return "<";
            case Op::Le:
                return "<=";
            default:
                return "Unknown";
        }
    }
    CompareSymExpr(Op op, SymExprPtr lhs, SymExprPtr rhs)
        : SymExpr(lhs->unknown || rhs->unknown),
          op_(op),
          lhs_(std::move(lhs)),
          rhs_(std::move(rhs)) {}
    ~CompareSymExpr() override = default;
    Op getOp() const { return op_; }
    SymExprPtr getLhs() const { return lhs_; }
    SymExprPtr getRhs() const { return rhs_; }

   private:
    Op op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};
using CompareSymExprPtr = std::shared_ptr<CompareSymExpr>;

// 范围表达式
class RangeSymExpr : public VarSymExpr {
   public:
    static constexpr Kind KindT = Kind::Range;

    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return "Range"; }
    std::string toString() const override {
        return "([Range]" + low_->toString() + " to " + high_->toString() + ")";
    }

    RangeSymExpr(std::string name, SymExprPtr low, SymExprPtr high)
        : VarSymExpr(std::move(name)),
          low_(std::move(low)),
          high_(std::move(high)) {}
    RangeSymExpr(SymExprPtr low, SymExprPtr high)
        : VarSymExpr("Range"), low_(std::move(low)), high_(std::move(high)) {}
    ~RangeSymExpr() override = default;

    SymExprPtr getLow() const { return low_; }
    SymExprPtr getHigh() const { return high_; }

   private:
    SymExprPtr low_;
    SymExprPtr high_;
};
using RangeSymExprPtr = std::shared_ptr<RangeSymExpr>;

// 指针表达式
class LocSymExpr : public VarSymExpr {
   public:
    static constexpr Kind KindT = Kind::Loc;

    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return "Loc"; }
    std::string toString() const override { return "[Loc]"; }

    ~LocSymExpr() override = default;
    LocSymExpr(std::string name, MemoryRegionPtr region)
        : VarSymExpr(std::move(name)), region_(std::move(region)) {}
    explicit LocSymExpr(MemoryRegionPtr region)
        : VarSymExpr("Loc"), region_(std::move(region)) {}
    MemoryRegionPtr getRegion() const { return region_; }

   private:
    MemoryRegionPtr region_;
};
using LocSymExprPtr = std::shared_ptr<LocSymExpr>;