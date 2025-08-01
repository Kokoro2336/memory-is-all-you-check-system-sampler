#include "utils.h"
#include <llvm/IR/DebugInfo.h>
#include "SymExprManager.h"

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
    const auto& same_expr = createCompare(lhs, rhs, CompareSymExpr::Op::Eq);
    return solver.checkFeasible(same_expr);
}
