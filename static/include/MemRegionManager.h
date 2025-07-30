#pragma once

#include <llvm/IR/Instruction.h>
#include <unordered_map>
#include "MemoryRegion.h"
#include "SymExpr.h"

// 单例模式 用于管理内存区域的创建和子区域的映射
class MemRegionManager {
   public:
    static MemRegionManager& getInstance() {
        static MemRegionManager instance;
        return instance;
    }
    MemRegionManager(const MemRegionManager&) = delete;
    MemRegionManager& operator=(const MemRegionManager&) = delete;
    MemRegionManager(MemRegionManager&&) = delete;
    MemRegionManager& operator=(MemRegionManager&&) = delete;

    // 创建变量区域
    VarRegionPtr createVarRegion(const llvm::Value* value,
                                 const SymExprPtr& size = nullptr) {
        auto region = std::make_shared<VarRegion>(value, size);
        return region;
    }

    // 创建全局变量区域
    GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* global,
                                       const SymExprPtr& size = nullptr) {
        auto it = globalRegions_.find(global);
        if (it != globalRegions_.end())
            return it->second;
        auto region = std::make_shared<GlobalRegion>(global, size);
        globalRegions_[global] = region;
        return region;
    }
    // 创建函数区域
    FunctionRegionPtr createFunctionRegion(const llvm::Function* func,
                                           const SymExprPtr& size = nullptr) {
        auto it = functionRegions_.find(func);
        if (it != functionRegions_.end())
            return it->second;
        auto region = std::make_shared<FunctionRegion>(func, size);
        functionRegions_[func] = region;
        return region;
    }

    // 创建符号化区域
    SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                           const SymExprPtr& size = nullptr) {
        auto region = std::make_shared<SymbolicRegion>(inst, size);
        return region;
    }

    // 创建元素区域
    ElementRegionPtr createElementRegion(const MemoryRegionPtr& base,
                                         const SymExprPtr& offset,
                                         const SymExprPtr& size = nullptr) {
        RegionOffset key(base, offset);
        auto it = elementRegions_.find(key);
        if (it != elementRegions_.end())
            return it->second;
        auto region = std::make_shared<ElementRegion>(base, offset, size);
        elementRegions_[key] = region;
        return region;
    }

   private:
    MemRegionManager() = default;

    // caches
    std::unordered_map<const llvm::GlobalVariable*, GlobalRegionPtr>
        globalRegions_;
    std::unordered_map<const llvm::Function*, FunctionRegionPtr>
        functionRegions_;
    std::unordered_map<RegionOffset, ElementRegionPtr> elementRegions_;
};

// 辅助函数/宏
#define MEM_REGION_MANAGER MemRegionManager::getInstance()
inline VarRegionPtr createVarRegion(const llvm::Value* value,
                                    const SymExprPtr& size) {
    return MEM_REGION_MANAGER.createVarRegion(value, size);
}
inline GlobalRegionPtr createGlobalRegion(const llvm::GlobalVariable* global,
                                          const SymExprPtr& size) {
    return MEM_REGION_MANAGER.createGlobalRegion(global, size);
}
inline FunctionRegionPtr createFunctionRegion(const llvm::Function* func,
                                              const SymExprPtr& size) {
    return MEM_REGION_MANAGER.createFunctionRegion(func, size);
}
inline SymbolicRegionPtr createSymbolicRegion(const llvm::Instruction* inst,
                                              const SymExprPtr& size) {
    return MEM_REGION_MANAGER.createSymbolicRegion(inst, size);
}
inline ElementRegionPtr createElementRegion(const MemoryRegionPtr& base,
                                            const SymExprPtr& offset,
                                            const SymExprPtr& size) {
    return MEM_REGION_MANAGER.createElementRegion(base, offset, size);
}
