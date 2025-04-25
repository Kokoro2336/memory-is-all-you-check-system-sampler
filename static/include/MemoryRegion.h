#pragma once

#include "SymExpr.h"
#include "def.h"
#include "llvm/IR/Instruction.h"

// 对内存位置的建模
class MemoryRegion {
   public:
    IdType id;
    IdType getId() const { return id; }

    enum class Kind { Symbolic, Var, Element };

    SymExprPtr size = nullptr;

    virtual ~MemoryRegion() = default;
    virtual Kind getKind() const = 0;

    explicit MemoryRegion(const SymExprPtr& size);

    std::string getKindString() const {
        switch (getKind()) {
            case Kind::Symbolic:
                return "Symbolic";
            case Kind::Var:
                return "Var";
            case Kind::Element:
                return "Element";
        }
        return "Unknown";
    }
};
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

// 动态分配的内存区域(malloc)
class SymbolicRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Symbolic;
    const llvm::Instruction* allocInst;

    Kind getKind() const override { return KindT; }

    SymbolicRegion(const llvm::Instruction* inst, const SymExprPtr& size,
                   bool isFreed = false)
        : MemoryRegion(size), allocInst(inst), isFreed_(isFreed) {}
    void setFreed() { isFreed_ = true; }
    bool isFreed() const { return isFreed_; }

   private:
    bool isFreed_ = false;
};
using SymbolicRegionPtr = std::shared_ptr<SymbolicRegion>;

// 全局变量或栈变量
class VarRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Var;
    const llvm::Value* var;
    VarRegion(const llvm::Value* v, const SymExprPtr& size)
        : MemoryRegion(size), var(v) {}
    Kind getKind() const override { return KindT; }
};
using VarRegionPtr = std::shared_ptr<VarRegion>;

// 子区域
class ElementRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Element;
    MemoryRegionPtr base;
    SymExprPtr offset;
    ElementRegion(const MemoryRegionPtr& base, const SymExprPtr& offset,
                  const SymExprPtr& size)
        : MemoryRegion(size), base(base), offset(offset) {}
    Kind getKind() const override { return KindT; }
};
using ElementRegionPtr = std::shared_ptr<ElementRegion>;
