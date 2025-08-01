#include "ProgramState.h"
#include <llvm/IR/Constant.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Module.h>
#include <llvm/IR/Value.h>
#include <llvm/Support/Casting.h>
#include <cstdint>
#include <unordered_map>
#include <vector>
#include "Log.h"
#include "MemRegionManager.h"
#include "SymExpr.h"
#include "SymExprManager.h"

SymExprPtr ProgramState::value2SymExpr(llvm::Value* V) {
    // 首先尝试从环境中查找
    auto ptr = envLookup(V);
    if (ptr) {
        return ptr;
    }
    // Constant
    if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(V)) {
        ptr = createConst(ci->getValue().getZExtValue());
    }
    if (llvm::dyn_cast<llvm::ConstantPointerNull>(V)) {
        ptr = createConst(0);
    }
    if (auto* f = llvm::dyn_cast<llvm::Function>(V)) {
        uint64_t size = dataLayout_.getPointerSize();
        auto size_expr = createConst(size);
        auto region = createFunctionRegion(f, size_expr);
        ptr = createLoc(region);
    }
    return ptr;
}

SymExprPtr ProgramState::value2SymExprOrNew(llvm::Value* V) {
    // 首先尝试从环境中查找
    auto ptr = value2SymExpr(V);
    if (ptr) {
        return ptr;
    }
    return createVar(V);
}

/*
    清除所有 "死" 符号，这些符号不应该被合并到父状态中q
    首先标记所有活的符号，规则如下：
    1. env 中对全局变量和函数返回值的重新绑定
    2. 如果活着的env符号是指针，递归标记所有其可达Mem符号为活
*/

void ProgramState::cleanDeadSymbols(llvm::Value* ret) {
    std::set<const llvm::Value*> live_symbols;

    // 1. 全局变量
    for (const auto& [value, sym] : env_.getMap()) {
        if (llvm::isa<llvm::GlobalValue>(value)) {
            LOG_INFO("Marking global variable {} as live",
                     value->getName().str());
            live_symbols.insert(value);
            if (sym->is<LocSymExpr>()) {
                auto loc_sym = std::static_pointer_cast<LocSymExpr>(sym);
                if (loc_sym->getRegion()) {
                    markEscaping(loc_sym->getRegion());
                }
            }
        }
    }
    // 2. 函数返回值
    if (ret) {
        live_symbols.insert(ret);
        auto ret_sym = envLookup(ret);
        if (ret_sym && ret_sym->is<LocSymExpr>()) {
            auto loc_sym = std::static_pointer_cast<LocSymExpr>(ret_sym);
            if (loc_sym->getRegion()) {
                markEscaping(loc_sym->getRegion());
            }
        }
    }

    // 3. 递归标记所有内存区域
    std::unordered_map<MemoryRegionPtr, std::vector<MemoryRegionPtr>>
        subregion_map;
    // 构建子区域map来获得高校的子区域查询
    for (const auto& [mem, sym] : store_.getMap()) {
        if (sym && sym->is<LocSymExpr>()) {
            auto loc_sym = std::static_pointer_cast<LocSymExpr>(sym);
            if (loc_sym->getRegion()) {
                subregion_map[loc_sym->getRegion()].push_back(mem);
            }
        }
    }
    std::unordered_set<MemoryRegionPtr> live_regions;
    for (const auto& m : escapedMemRegions_) {
        // 递归标记所有区域
        markReachableRegions(m, subregion_map, live_regions);
    }

    // 4. 清除所有不活跃的符号
    auto& env_map = env_.getMap();
    for (auto it = env_map.begin(); it != env_map.end();) {
        if (live_symbols.contains(it->first)) {
            ++it;  // 保留活跃符号
        } else {
            it = env_map.erase(it);  // 删除死符号
        }
    }
    auto& store_map = store_.getMap();
    for (auto it = store_map.begin(); it != store_map.end();) {
        if (live_regions.contains(it->first)) {
            ++it;  // 保留活跃区域
        } else {
            it = store_map.erase(it);  // 删除死区域
        }
    }
}

void ProgramState ::markReachableRegions(
    const MemoryRegionPtr& region,
    std::unordered_map<MemoryRegionPtr, std::vector<MemoryRegionPtr>>&
        subregion_map,
    std::unordered_set<MemoryRegionPtr>& live_regions) {
    // 如果已经标记过，直接返回
    if (!region || live_regions.contains(region))
        return;
    auto sym = storeLookup(region);
    if (!sym)
        return;
    // 标记当前区域为活跃
    live_regions.insert(region);
    LOG_INFO("Marking region {} as reachable", region->toString());
    // 如果是LocSymExpr，标记其区域为逃逸
    if (sym->is<LocSymExpr>()) {
        auto loc_sym = std::static_pointer_cast<LocSymExpr>(sym);
        if (loc_sym->getRegion()) {
            markReachableRegions(loc_sym->getRegion(), subregion_map,
                                 live_regions);
        }
    }
    // 递归标记所有子区域
    auto it = subregion_map.find(region);
    if (it != subregion_map.end()) {
        for (const auto& sub_region : it->second) {
            markReachableRegions(sub_region, subregion_map, live_regions);
        }
    }
}