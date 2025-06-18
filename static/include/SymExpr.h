#pragma once

#include <llvm/IR/Value.h>
#include <memory>
#include <string>
#include <utility>
#include "Def.h"

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

// 前向声明
class SymExpr;
using SymExprPtr = std::shared_ptr<SymExpr>;

// 符号表达式的基类
class SymExpr {
   public:
    enum class Kind { Const, Var, Binary, Compare, Loc, Range };

    // 构造函数接收 Kind，由子类传入
    explicit SymExpr(Kind k, bool unknown = false);
    virtual ~SymExpr();

    // getKind() 仍然是虚函数，但将在 CRTP 基类中实现
    virtual Kind getKind() const = 0;

    // KindToString() 现在有了默认实现，子类不再需要重写
    virtual std::string KindToString() const = 0;
    virtual std::string toString() const = 0;

    // is<T> 模板函数可以简化类型检查
    template <typename T>
    bool is() const {
        return getKind() == T::KindT;
    }

    IdType id;
    IdType getId() const { return id; }

    Kind kind;
    bool unknown;
    bool isUnknown() const { return unknown; }
};

inline std::string KindToString(SymExpr::Kind kind) {
    switch (kind) {
        case SymExpr::Kind::Const:
            return "Const";
        case SymExpr::Kind::Var:
            return "Var";
        case SymExpr::Kind::Binary:
            return "Binary";
        case SymExpr::Kind::Compare:
            return "Compare";
        case SymExpr::Kind::Loc:
            return "Loc";
        case SymExpr::Kind::Range:
            return "Range";
        default:
            return "Unknown";
    }
}

template <typename Derived, SymExpr::Kind K>
class SymExprBase : public SymExpr {
   public:
    static constexpr Kind KindT = K;
    // 自动为所有子类实现 getKind()，不再需要在子类中重复编写
    Kind getKind() const override { return KindT; }
    // KindToString() 的默认实现
    std::string KindToString() const override { return ::KindToString(KindT); }
    friend Derived;
    // 构造函数将 Kind 传递给 SymExpr 基类

   private:
    explicit SymExprBase(bool unknown = false) : SymExpr(KindT, unknown) {}
};

// 编译期常量表达式
class ConstSymExpr : public SymExprBase<ConstSymExpr, SymExpr::Kind::Const> {
   public:
    static constexpr Kind KindT = Kind::Const;

    explicit ConstSymExpr(ConstType value) : value_(value) {}

    ~ConstSymExpr() override = default;
    ConstType getValue() const { return value_; }
    std::string toString() const override {
        return "([Const] val:" + std::to_string(value_) + ")";
    }

   private:
    ConstType value_;
};
using ConstSymExprPtr = std::shared_ptr<ConstSymExpr>;

// 变量表达式
// 用来表示编译期间不明确的变量
class VarSymExpr : public SymExprBase<VarSymExpr, SymExpr::Kind::Var> {
   public:
    VarSymExpr() : SymExprBase(true) {}
    explicit VarSymExpr(std::string name)
        : SymExprBase(true), name_(std::move(name)) {}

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
class BinarySymExpr : public SymExprBase<BinarySymExpr, SymExpr::Kind::Binary> {
   public:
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
        : SymExprBase(lhs->unknown || rhs->unknown),
          op_(op),
          lhs_(lhs),
          rhs_(rhs) {}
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
class CompareSymExpr
    : public SymExprBase<CompareSymExpr, SymExpr::Kind::Compare> {
   public:
    using CompareSymExprPtr = std::shared_ptr<CompareSymExpr>;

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
        : SymExprBase(lhs->unknown || rhs->unknown),
          op_(op),
          lhs_(lhs),
          rhs_(rhs) {}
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
    bool isNull() const { return region_ == nullptr; }

    bool compareNull(llvm::Value* value) const;

   private:
    MemoryRegionPtr region_ = nullptr;
};
using LocSymExprPtr = std::shared_ptr<LocSymExpr>;