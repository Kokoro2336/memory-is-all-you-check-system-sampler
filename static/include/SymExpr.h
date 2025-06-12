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
    explicit SymExpr(bool unknown = false);

    Kind kind;
    bool isConst() const { return kind == Kind::Const; }
    bool isVar() const { return kind == Kind::Var; }
    bool isBinary() const { return kind == Kind::Binary; }
    bool isCompare() const { return kind == Kind::Compare; }
    bool isLoc() const { return kind == Kind::Loc; }
    bool isRange() const { return kind == Kind::Range; }
    virtual std::string KindToString() const = 0;
    virtual std::string toString() const = 0;

    virtual ~SymExpr();
    virtual Kind getKind() const = 0;

    IdType id;  // 符号表达式的唯一标识符
    IdType getId() const { return id; }

    bool unknown;  // 是否是未知的表达式
    bool isUnknown() const { return unknown; }
};

using SymExprPtr = std::shared_ptr<SymExpr>;
// 编译期常量表达式
class ConstSymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Const;

    explicit ConstSymExpr(ConstType value) : SymExpr(false), value_(value) {
        kind = KindT;
    }

    ~ConstSymExpr() override = default;
    Kind getKind() const override { return KindT; }
    ConstType getValue() const { return value_; }
    std::string KindToString() const override { return "Const"; }
    std::string toString() const override {
        return "([Const] val:" + std::to_string(value_) + ")";
    }

   private:
    ConstType value_;
};
using ConstSymExprPtr = std::shared_ptr<ConstSymExpr>;

// 变量表达式
// 用来表示编译期间不明确的变量
class VarSymExpr : public SymExpr {
   public:
    static constexpr Kind KindT = Kind::Var;
    VarSymExpr() : SymExpr(true) { kind = KindT; }
    explicit VarSymExpr(std::string name)
        : SymExpr(true), name_(std::move(name)) {}

    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return "Var"; }
    std::string toString() const override {
        return "([Var] name : " + name_ + ")";
    }

    ~VarSymExpr() override = default;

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

    BinarySymExpr(Op op, const SymExprPtr& lhs, const SymExprPtr& rhs)
        : SymExpr(lhs->unknown || rhs->unknown), op_(op), lhs_(lhs), rhs_(rhs) {
        kind = KindT;
    }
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
    using CompareSymExprPtr = std::shared_ptr<CompareSymExpr>;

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
    CompareSymExpr(Op op, const SymExprPtr& lhs, const SymExprPtr& rhs)
        : SymExpr(lhs->unknown || rhs->unknown), op_(op), lhs_(lhs), rhs_(rhs) {
        kind = KindT;
    }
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

    RangeSymExpr(std::string name, const SymExprPtr& low,
                 const SymExprPtr& high)
        : VarSymExpr(std::move(name)), low_(low), high_(high) {
        kind = KindT;
    }
    RangeSymExpr(const SymExprPtr& low, const SymExprPtr& high)
        : VarSymExpr("Range"), low_(low), high_(high) {
        kind = KindT;
    }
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
    LocSymExpr(std::string name, const MemoryRegionPtr& region)
        : VarSymExpr(std::move(name)), region_(region) {
        kind = KindT;
    }
    explicit LocSymExpr(const MemoryRegionPtr& region)
        : VarSymExpr("Loc"), region_(region) {
        kind = KindT;
    }
    MemoryRegionPtr getRegion() const { return region_; }

   private:
    MemoryRegionPtr region_;
};
using LocSymExprPtr = std::shared_ptr<LocSymExpr>;