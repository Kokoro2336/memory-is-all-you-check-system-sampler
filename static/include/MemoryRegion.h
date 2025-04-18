#pragma once
#include "SymExpr.h"
#include "llvm/IR/Instruction.h"

// 对内存位置的建模
class MemoryRegion {
   public:
    using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;
    enum class RegionType { Symbolic, Var, Element };
    SymExpr::SymExprPtr size = nullptr;
    virtual ~MemoryRegion() = default;
    virtual RegionType getType() const = 0;
    MemoryRegion(SymExpr::SymExprPtr size) : size(size) {}
};

// 动态分配的内存区域(malloc)
class SymbolicRegion : public MemoryRegion {
   public:
    const llvm::Instruction* allocInst;
    SymbolicRegion(const llvm::Instruction* inst, SymExpr::SymExprPtr size,
                   bool isFreed = false)
        : MemoryRegion(size), allocInst(inst), isFreed_(isFreed) {}
    void setFreed() { isFreed_ = true; }
    bool isFreed() const { return isFreed_; }
    RegionType getType() const { return RegionType::Symbolic; }

   private:
    bool isFreed_ = false;
};

// 全局变量或栈变量
class VarRegion : public MemoryRegion {
   public:
    const llvm::Value* var;
    VarRegion(const llvm::Value* v, SymExpr::SymExprPtr size)
        : MemoryRegion(size), var(v) {}
    RegionType getType() const override { return RegionType::Var; }
};

// 子区域
class ElementRegion : public MemoryRegion {
   public:
    MemoryRegion::MemoryRegionPtr base;
    SymExpr::SymExprPtr offset;
    ElementRegion(MemoryRegion::MemoryRegionPtr base,
                  SymExpr::SymExprPtr offset, SymExpr::SymExprPtr size)
        : MemoryRegion(size), base(base), offset(offset) {}
    RegionType getType() const override { return RegionType::Element; }
};
