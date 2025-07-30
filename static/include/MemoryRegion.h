#pragma once

#include <memory>
#include "Def.h"
#include "SymExpr.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Instruction.h"

// 对内存位置的建模
class MemoryRegion {
   public:
    IdType id;
    IdType getId() const { return id; }

    enum class Kind { Symbolic, Var, Element, Global, Function };
    enum class ElementKind {
        BaseElement,    // 基本元素
        ArrayElement,   // 数组的元素
        StructElement,  // 结构体的元素
    };
    ElementKind elementKind;
    ElementKind getElementKind() const { return elementKind; }
    std::string toString() const {
        return "MemoryRegion: " + getKindString() + ", ElementKind: " +
               std::to_string(static_cast<int>(elementKind)) +
               ", Size: " + (size ? size->toString() : "Unknown");
    }

    template <Kind K>
    bool is() const {
        return getKind() == K;
    }

    SymExprPtr size = nullptr;

    virtual ~MemoryRegion() = default;
    virtual Kind getKind() const = 0;

    std::string getKindString() const {
        switch (getKind()) {
            case Kind::Symbolic:
                return "Symbolic";
            case Kind::Var:
                return "Var";
            case Kind::Element:
                return "Element";
            case Kind::Global:
                return "Global";
            case Kind::Function:
                return "Function";
        }
        return "Unknown";
    }

   protected:
    explicit MemoryRegion(const SymExprPtr& size,
                          ElementKind kind = ElementKind::BaseElement);
};
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;
// CRTP 基类，用于消除样板代码
template <typename Derived, MemoryRegion::Kind K>
class MemoryRegionBase : public MemoryRegion {
   public:
    static constexpr Kind KindT = K;
    Kind getKind() const override { return KindT; }
    friend Derived;

   protected:
    explicit MemoryRegionBase(const SymExprPtr& size) : MemoryRegion(size) {}
};
// 动态分配的内存区域(malloc)
class SymbolicRegion
    : public MemoryRegionBase<SymbolicRegion, MemoryRegion::Kind::Symbolic> {
   public:
    const llvm::Instruction* allocInst;
    SymbolicRegion(const llvm::Instruction* inst, const SymExprPtr& size)
        : MemoryRegionBase(size), allocInst(inst) {}
};
using SymbolicRegionPtr = std::shared_ptr<SymbolicRegion>;

// 栈变量
class VarRegion : public MemoryRegionBase<VarRegion, MemoryRegion::Kind::Var> {
   public:
    const llvm::Value* var;
    VarRegion(const llvm::Value* v, const SymExprPtr& size)
        : MemoryRegionBase(size), var(v) {}
};
using VarRegionPtr = std::shared_ptr<VarRegion>;

// 全局变量
class GlobalRegion
    : public MemoryRegionBase<GlobalRegion, MemoryRegion::Kind::Global> {
   public:
    const llvm::GlobalVariable* var;
    GlobalRegion(const llvm::GlobalVariable* v, const SymExprPtr& size)
        : MemoryRegionBase(size), var(v) {}
};
using GlobalRegionPtr = std::shared_ptr<GlobalRegion>;

// 数组子区域
class ElementRegion
    : public MemoryRegionBase<ElementRegion, MemoryRegion::Kind::Element> {
   public:
    const MemoryRegionPtr base;
    const SymExprPtr offset;
    ElementRegion(const MemoryRegionPtr& base, const SymExprPtr& offset,
                  const SymExprPtr& size)
        : MemoryRegionBase(size), base(base), offset(offset) {}

    Kind getKind() const override { return KindT; }
    SymExprPtr getOffset() const { return offset; }
};
using ElementRegionPtr = std::shared_ptr<ElementRegion>;

// 函数区域
class FunctionRegion
    : public MemoryRegionBase<FunctionRegion, MemoryRegion::Kind::Function> {
   public:
    const llvm::Function* getFunction() const { return func_; }
    explicit FunctionRegion(const llvm::Function* f, const SymExprPtr& size)
        : MemoryRegionBase(size), func_(f) {}
    std::string toString() const {
        return "FunctionRegion: " + func_->getName().str();
    }

   private:
    const llvm::Function* func_;
};
using FunctionRegionPtr = std::shared_ptr<FunctionRegion>;

struct RegionOffset {
    MemoryRegionPtr region;
    SymExprPtr offset;

    bool operator==(const RegionOffset& other) const {
        return region == other.region && offset == other.offset;
    }

    RegionOffset(const MemoryRegionPtr& r, const SymExprPtr& o)
        : region(r), offset(o) {}
};

// hash
template <>
struct std::hash<RegionOffset> {
    size_t operator()(const RegionOffset& key) const {
        size_t h1 = std::hash<MemoryRegionPtr>{}(key.region);
        size_t h2 = std::hash<SymExprPtr>{}(key.offset);
        return h1 ^ (h2 << 1);  // 简单组合哈希
    }
};