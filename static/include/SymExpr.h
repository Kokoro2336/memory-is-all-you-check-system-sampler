#pragma once

#include <llvm/IR/Value.h>
#include <memory>
#include <string>
#include "Def.h"

class MemoryRegion;
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

// 符号表达式的基类
class SymExpr {
   public:
    enum class Kind { Const, Var, Binary, Compare, Loc, Unary };

    explicit SymExpr(Kind k, bool unknown = false);
    virtual ~SymExpr();

    virtual Kind getKind() const = 0;
    virtual std::string KindToString() const = 0;
    virtual std::string toString() const = 0;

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
        default:
            return "Unknown";
    }
}

using SymExprPtr = std::shared_ptr<SymExpr>;
template <typename Derived, SymExpr::Kind K>
class SymExprBase : public SymExpr {
   public:
    static constexpr Kind KindT = K;
    Kind getKind() const override { return KindT; }
    std::string KindToString() const override { return ::KindToString(KindT); }
    friend Derived;

   protected:
    explicit SymExprBase(bool unknown = false) : SymExpr(KindT, unknown) {}
};

// 编译期常量表达式
class ConstSymExpr : public SymExprBase<ConstSymExpr, SymExpr::Kind::Const> {
   public:
    explicit ConstSymExpr(ConstType value)
        : SymExprBase(false), value_(value) {}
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
class VarSymExpr : public SymExprBase<VarSymExpr, SymExpr::Kind::Var> {
   public:
    explicit VarSymExpr(const llvm::Value* value)
        : SymExprBase(true), value_(value) {}
    ~VarSymExpr() override = default;

    std::string toString() const override {
        return "([Var] name : " + std::to_string(getId()) + ")";
    }
    const llvm::Value* getValue() const { return value_; }

   private:
    const llvm::Value* value_ = nullptr;  // 可选的LLVM值引用
};
using VarSymExprPtr = std::shared_ptr<VarSymExpr>;

// 为二元和比较表达式设计的通用 CRTP 基类
template <typename Derived, SymExpr::Kind K, typename OpEnum>
class BinOpSymExpr : public SymExprBase<Derived, K> {
   public:
    std::string toString() const override {
        // 使用 static_cast 调用派生类中的 OptoString
        return "([" + this->KindToString() + "] " + lhs_->toString() + " " +
               static_cast<const Derived*>(this)->OptoString() + " " +
               rhs_->toString() + ")";
    }

    OpEnum getOp() const { return op_; }
    SymExprPtr getLhs() const { return lhs_; }
    SymExprPtr getRhs() const { return rhs_; }
    friend Derived;

   protected:
    BinOpSymExpr(const SymExprPtr& lhs, const SymExprPtr& rhs, OpEnum op)
        : SymExprBase<Derived, K>(lhs->unknown || rhs->unknown),
          op_(op),
          lhs_(lhs),
          rhs_(rhs) {}
    ~BinOpSymExpr() override = default;

   private:
    OpEnum op_;
    SymExprPtr lhs_;
    SymExprPtr rhs_;
};

// 二元运算符表达式
enum class BinarySymExprOp {
    Add,
    Sub,
    Mul,
    Div,
    And,
    Or,
    Xor,
    Shl,
    AShr,
    LShr,
    Mod
};
class BinarySymExpr : public BinOpSymExpr<BinarySymExpr, SymExpr::Kind::Binary,
                                          BinarySymExprOp> {
   public:
    using Op = BinarySymExprOp;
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
            case Op::And:
                return "&";
            case Op::Or:
                return "|";
            case Op::Xor:
                return "^";
            case Op::Shl:
                return "<<";
            case Op::AShr:
            case Op::LShr:
                return ">>";
            case Op::Mod:
                return "%";
            default:
                return "UnknownOp";
        }
    }
    template <typename T>
    static T ApplyBinary(T lhs, T rhs, Op op) {
        switch (op) {
            case Op::Add:
                return lhs + rhs;
            case Op::Sub:
                return lhs - rhs;
            case Op::Mul:
                return lhs * rhs;
            case Op::Div:
                return lhs / rhs;
            case Op::And:
                return lhs & rhs;
            case Op::Or:
                return lhs | rhs;
            case Op::Xor:
                return lhs ^ rhs;
            case Op::Shl:
                return lhs << rhs;
            case Op::AShr:
            case Op::LShr:
                return lhs >> rhs;
            case Op::Mod:
                return lhs % rhs;
        }
    }

    BinarySymExpr(const SymExprPtr& lhs, const SymExprPtr& rhs, Op op)
        : BinOpSymExpr(lhs, rhs, op) {}
};
using BinarySymExprPtr = std::shared_ptr<BinarySymExpr>;

// 比较表达式
enum class CompareSymExprOp { Eq, Ne, Gt, Ge, Lt, Le };
class CompareSymExpr
    : public BinOpSymExpr<CompareSymExpr, SymExpr::Kind::Compare,
                          CompareSymExprOp> {
   public:
    using Op = CompareSymExprOp;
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
                return "UnknownOp";
        }
    }

    CompareSymExpr(const SymExprPtr& lhs, const SymExprPtr& rhs, Op op)
        : BinOpSymExpr(lhs, rhs, op) {}
};
using CompareSymExprPtr = std::shared_ptr<CompareSymExpr>;

// 单目运算符
enum class UnarySymExprOp { Not, Neg, BitwiseNot };
class UnarySymExpr : public SymExprBase<UnarySymExpr, SymExpr::Kind::Unary> {
   public:
    using Op = UnarySymExprOp;
    std::string toString() const override {
        return "([" + this->KindToString() + "] " + OptoString() + " " +
               operand_->toString() + ")";
    }
    std::string OptoString() const {
        switch (op_) {
            case Op::Not:
                return "!";
            case Op::Neg:
                return "-";
            case Op::BitwiseNot:
                return "~";
            default:
                return "UnknownOp";
        }
    }
    Op getOp() const { return op_; }
    SymExprPtr getOperand() const { return operand_; }

    UnarySymExpr(Op op, const SymExprPtr& operand)
        : SymExprBase<UnarySymExpr, SymExpr::Kind::Unary>(operand->unknown),
          op_(op),
          operand_(operand) {}

   private:
    Op op_;
    SymExprPtr operand_;
};
using UnarySymExprPtr = std::shared_ptr<UnarySymExpr>;

// 指针表达式
class LocSymExpr : public SymExprBase<LocSymExpr, SymExpr::Kind::Loc> {
   public:
    enum class State {
        UNBIND,  // 绑了了一个最小区域的指针，需要根据后续调用动态确定绑定大小，一般出现在load没记录的指针时，需要添加一个这个标志
        UNKNOWN,    // 未知指针,可能为空可能为其他,需要动态分析
        ISNULL,     // 确认空指针
        CONFIRMED,  // 确认非空的指针
    };
    State state;
    std::string toString() const override;

    ~LocSymExpr() override = default;
    explicit LocSymExpr(const MemoryRegionPtr& region,
                        State state = State::CONFIRMED)
        : SymExprBase(true), state(state), region_(region) {}
    LocSymExpr(const LocSymExpr& other, State new_state)
        : SymExprBase(other.unknown),
          state(new_state),
          region_(other.region_) {}

    bool MayBeNull() const {
        return state == State::UNKNOWN || state == State::ISNULL;
    }
    bool IsNull() const { return state == State::ISNULL; }
    State getState() const { return state; }

    MemoryRegionPtr getRegion() const { return region_; }

   private:
    MemoryRegionPtr region_ = nullptr;
};
using LocSymExprPtr = std::shared_ptr<LocSymExpr>;