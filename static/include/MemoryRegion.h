#pragma once

#include <memory>
#include <vector>
#include "Def.h"
#include "SymExpr.h"
#include "llvm/IR/Function.h"
#include "llvm/IR/Instruction.h"

class ElementRegion;
using ElementRegionPtr = std::shared_ptr<ElementRegion>;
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

    SymExprPtr size = nullptr;

    virtual ~MemoryRegion() = default;
    virtual Kind getKind() const = 0;

    explicit MemoryRegion(const SymExprPtr& size,
                          ElementKind kind = ElementKind::BaseElement);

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

    void addSubRegion(const ElementRegionPtr& subRegion) {
        subRegions_.push_back(subRegion);
    }

    std::vector<std::shared_ptr<ElementRegion>>& getSubRegions() {
        return subRegions_;
    }

    // 通过函数查找子区域
    template <typename Func>
    ElementRegionPtr findSubRegions(Func func) {
        std::vector<ElementRegionPtr> result;
        for (const auto& ptr : subRegions_) {
            if (func(ptr)) {
                return ptr;
            }
        }
        return nullptr;
    }

   protected:
    std::vector<std::shared_ptr<ElementRegion>> subRegions_;
};
using MemoryRegionPtr = std::shared_ptr<MemoryRegion>;

// 动态分配的内存区域(malloc)
class SymbolicRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Symbolic;
    const llvm::Instruction* allocInst;

    Kind getKind() const override { return KindT; }

    SymbolicRegion(const llvm::Instruction* inst, const SymExprPtr& size)
        : MemoryRegion(size), allocInst(inst) {}
};
using SymbolicRegionPtr = std::shared_ptr<SymbolicRegion>;

// 栈变量
class VarRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Var;
    const llvm::Value* var;
    VarRegion(const llvm::Value* v, const SymExprPtr& size)
        : MemoryRegion(size), var(v) {}
    Kind getKind() const override { return KindT; }
};
using VarRegionPtr = std::shared_ptr<VarRegion>;

// 全局变量
class GlobalRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Global;
    const llvm::GlobalVariable* var;
    GlobalRegion(const llvm::GlobalVariable* v, const SymExprPtr& size)
        : MemoryRegion(size), var(v) {}
    Kind getKind() const override { return KindT; }
};
using GlobalRegionPtr = std::shared_ptr<GlobalRegion>;

// 子区域
class ElementRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Element;
    MemoryRegionPtr base;
    SymExprPtr offset;
    ElementRegion(const MemoryRegionPtr& base, const SymExprPtr& offset,
                  const SymExprPtr& size, ElementKind kind)
        : MemoryRegion(size, kind), base(base), offset(offset) {}

    Kind getKind() const override { return KindT; }
    SymExprPtr getOffset() const { return offset; }
};
using ElementRegionPtr = std::shared_ptr<ElementRegion>;

class FunctionRegion : public MemoryRegion {
   public:
    static constexpr Kind KindT = Kind::Function;
    explicit FunctionRegion(const llvm::Function* f, const SymExprPtr& size)
        : MemoryRegion(size, ElementKind::BaseElement), func_(f) {}
    Kind getKind() const override { return KindT; }
    std::string toString() const {
        return "FunctionRegion: " + func_->getName().str();
    }
    const llvm::Function* getFunction() const { return func_; }

   private:
    const llvm::Function* func_;
};
using FunctionRegionPtr = std::shared_ptr<FunctionRegion>;