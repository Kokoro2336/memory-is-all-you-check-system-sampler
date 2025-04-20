#pragma once
#include <utility>

#include "SymExpr.h"
#include "llvm/IR/Instruction.h"

// 对内存位置的建模
class MemoryRegion {
   public:
    enum class RegionType { Symbolic, Var, Element };
    SymExprPtr size = nullptr;
    virtual ~MemoryRegion() = default;
    virtual RegionType getType() const = 0;
    explicit MemoryRegion(SymExprPtr size) : size(std::move(size)) {}
};
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

// 动态分配的内存区域(malloc)
class SymbolicRegion : public MemoryRegion {
   public:
    const llvm::Instruction* allocInst;
    SymbolicRegion(const llvm::Instruction* inst, SymExprPtr size,
                   bool isFreed = false)
        : MemoryRegion(std::move(size)), allocInst(inst), isFreed_(isFreed) {}
    void setFreed() { isFreed_ = true; }
    bool isFreed() const { return isFreed_; }
    RegionType getType() const override { return RegionType::Symbolic; }

   private:
    bool isFreed_ = false;
};
using SymbolicRegionPtr = std::shared_ptr<SymbolicRegion>;

// 全局变量或栈变量
class VarRegion : public MemoryRegion {
   public:
    const llvm::Value* var;
    VarRegion(const llvm::Value* v, SymExprPtr size)
        : MemoryRegion(std::move(size)), var(v) {}
    RegionType getType() const override { return RegionType::Var; }
};
using VarRegionPtr = std::shared_ptr<VarRegion>;

// 子区域
class ElementRegion : public MemoryRegion {
   public:
    MemoryRegionPtr base;
    SymExprPtr offset;
    ElementRegion(MemoryRegionPtr base, SymExprPtr offset, SymExprPtr size)
        : MemoryRegion(std::move(size)),
          base(std::move(base)),
          offset(std::move(offset)) {}
    RegionType getType() const override { return RegionType::Element; }
};
using ElementRegionPtr = std::shared_ptr<ElementRegion>;
