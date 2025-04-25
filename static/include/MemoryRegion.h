#pragma once

#include <memory>
#include <vector>
#include "SymExpr.h"
#include "def.h"
#include "llvm/IR/Instruction.h"

class ElementRegion;
using ElementRegionPtr = std::shared_ptr<ElementRegion>;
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

    void addSubRegion(const ElementRegionPtr& subRegion) {
        // 清理失效的弱指针
        // subRegions_.erase(
        //     std::remove_if(subRegions_.begin(), subRegions_.end(),
        //                    [](const std::weak_ptr<ElementRegion>& weakPtr) {
        //                        return weakPtr.expired();
        //                    }),
        //     subRegions_.end());
        // 添加新的子区域
        subRegions_.push_back(subRegion);
    }

    // 通过函数查找子区域
    template <typename Func>
    ElementRegionPtr findSubRegions(Func func) {
        std::vector<ElementRegionPtr> result;
        for (const auto& weak : subRegions_) {
            if (auto sub = weak.lock()) {
                if (func(sub)) {
                    return sub;
                }
            }
        }
        return nullptr;
    }

   protected:
    std::vector<std::weak_ptr<ElementRegion>> subRegions_;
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
    SymExprPtr getOffset() const { return offset; }
};
using ElementRegionPtr = std::shared_ptr<ElementRegion>;
