#include "utils.h"
#include <llvm/IR/DebugInfo.h>
#include "Log.h"
#include "MemoryRegionFactory.h"
#include "SymExprFactory.h"

MemoryRegionPtr getLocFromPtr(const SymExprPtr& ptr) {
    if (!std::dynamic_pointer_cast<LocSymExpr>(ptr)) {
        return nullptr;
    }
    return std::static_pointer_cast<LocSymExpr>(ptr)->getRegion();
}

std::string getInstructionWithDebugInfo(const llvm::Instruction* inst) {
    std::string info;
    llvm::raw_string_ostream rso(info);
    // 输出指令的 IR
    inst->print(rso);
    // 如果有调试信息，则附加文件名和行号
    if (const auto& dbgloc = inst->getDebugLoc()) {
        rso << " // ";
        rso << dbgloc->getFilename().str() << ":" << dbgloc->getLine();
    }
    rso.flush();
    return info;
}

bool isSame(const SymExprPtr& lhs, const SymExprPtr& rhs, Solver& solver) {
    if (lhs->isUnknown() != rhs->isUnknown()) {
        return false;  // 两个表达式的未知性必须相同
    }
    const auto& same_expr =
        SymExprFactory::createCompare(lhs, rhs, CompareSymExpr::Op::Eq);
    return solver.checkFeasible(same_expr);
}

MemoryRegionPtr findSubRegion(const MemoryRegionPtr& base,
                              const SymExprPtr& offset, ProgramState& ps_,
                              Solver& solver) {
    LOG_DEBUG("[findSubRegion] : offset : {} ", offset->toString());
    const auto* subs = ps_.getSubRegions(base);
    if (subs) {
        for (const auto& ptr : *subs) {
            auto ptr_offset = ptr->getOffset();
            if (isSame(ptr_offset, offset, solver)) {
                return ptr;
            }
        }
    }
    LOG_WARN("[findSubRegion] No subregion found for offset: {}",
             offset->toString());
    return nullptr;
}

ElementRegionPtr findOrCreateElementRegion(const MemoryRegionPtr& base,
                                           const SymExprPtr& offset,
                                           const SymExprPtr& size,
                                           ElementRegion::ElementKind kind,
                                           ProgramState& ps_, Solver& solver) {
    LOG_DEBUG("createElementRegion : offset : {} , size : {} ",
              offset->toString(), size->toString());
    auto ptr = findSubRegion(base, offset, ps_, solver);
    if (ptr) {
        LOG_DEBUG("findSubRegion!");
        return std::dynamic_pointer_cast<ElementRegion>(ptr);
    }
    auto ele = MemoryRegionFactory::createElement(base, offset, size, kind);
    ps_.addSubRegion(base, ele);
    return ele;
}