#include "TransferVisitor.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "debug.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"

using Value = llvm::Value;
using Function = llvm::Function;

namespace {
std::string getInstructionWithDebugInfo(llvm::Instruction* inst) {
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
}  // namespace

void TransferVisitor::handleStore(llvm::StoreInst* storeInst) {
    // *ptr = value;
    Value* ptr = storeInst->getPointerOperand();
    Value* value = storeInst->getValueOperand();
    auto value_expr = ps_.envLookup(value);
    auto ptr_expr = ps_.envLookup(ptr);

    ASSERT(ptr_expr->getKind() == SymExpr::Kind::Loc,
           "ptr is expected as a location SymExpr" +
               getInstructionWithDebugInfo(storeInst));
    // checker.checkPtrUse(ptr_expr);
    // Store the value in the location pointed to by ptr
    ps_.storeBind(std::static_pointer_cast<LocSymExpr>(ptr_expr)->getRegion(),
                  value_expr);
}
void TransferVisitor::handleLoad(llvm::LoadInst* loadInst) {
    // value = *ptr;
    Value* ptr = loadInst->getPointerOperand();
    Value* value = loadInst;

    auto ptr_expr = ps_.envLookup(ptr);
    if (!ptr_expr) {
        ERROR("ptr is not found in env(ptr is not initialized)" +
              getInstructionWithDebugInfo(loadInst));
        return;
    }
    ASSERT(ptr_expr->getKind() == SymExpr::Kind::Loc,
           "ptr is expected as a location SymExpr" +
               getInstructionWithDebugInfo(loadInst));
    // checker.checkPtrUse(ptr_expr);
    // Load the value from the location pointed to by ptr
    auto loc = std::static_pointer_cast<LocSymExpr>(ptr_expr)->getRegion();
    auto loc_expr = ps_.storeLookup(loc);
    if (!loc_expr) {
        ERROR("loc is not found in store(Use without init)" +
              getInstructionWithDebugInfo(loadInst));
        return;
    }
    // Bind the loaded value to the value variable
    ps_.envBind(value, std::move(loc_expr));
}

void TransferVisitor::handleCall(llvm::CallInst* callInst) {
    // Handle function calls
    Function* callee = callInst->getCalledFunction();
    if (!callee) {
        WARN("Indirect function call" + getInstructionWithDebugInfo(callInst));
        return;
    }
    if (callee->getName() == "malloc") {
        HandleMalloc(callInst);
    } else if (callee->getName() == "free") {
        HandleFree(callInst);
    } else {
        // find if it is user's function
    }
}

void TransferVisitor::HandleMalloc(llvm::CallInst* callInst) {
    // Handle malloc
    Value* size = callInst->getArgOperand(0);
    auto size_expr = ps_.value2SymExpr(size);
    // Create a new symbolic region for the malloc
    auto region = std::make_shared<SymbolicRegion>(callInst, size_expr);
    // Create a new LocSymExpr for the ptr returned by malloc
    auto ptr_expr = ps_.createLoc(region);  // create a new LocSymExpr
    // Bind the ptr to the environment
    ps_.envBind(callInst, ptr_expr);
    // Add the region to the mallocated regions
    ps_.mallocatedRegions.insert(region);
}

void TransferVisitor::HandleFree(llvm::CallInst* callInst) {
    // Handle free
    Value* ptr = callInst->getArgOperand(0);
    auto ptr_expr = ps_.envLookup(ptr);
    if (!ptr_expr) {
        ERROR("ptr is not found in env(ptr is not initialized)" +
              getInstructionWithDebugInfo(callInst));
        return;
    }
    ASSERT(ptr_expr->getKind() == SymExpr::Kind::Loc,
           "ptr is expected as a location SymExpr" +
               getInstructionWithDebugInfo(callInst));
    // Unbind the region from the store
    auto loc = std::static_pointer_cast<LocSymExpr>(ptr_expr)->getRegion();
    ASSERT(loc->getType() == MemoryRegion::RegionType::Symbolic,
           "loc is expected as a symbolic region" +
               getInstructionWithDebugInfo(callInst));
    auto symbolic_region = std::static_pointer_cast<SymbolicRegion>(loc);
    if (symbolic_region->isFreed()) {
        ERROR("double free" + getInstructionWithDebugInfo(callInst));
        return;
    }
    symbolic_region->setFreed();
}

void TransferVisitor::handleBinaryOperator(llvm::BinaryOperator* binOp) {}
void TransferVisitor::handleICmpInst(llvm::ICmpInst* icmpInst) {}
void TransferVisitor::handleAllocaInst(llvm::AllocaInst* allocInst) {}
void TransferVisitor::handleGetElementPtrInst(
    llvm::GetElementPtrInst* GepInst) {}
void TransferVisitor::handleSExtInst(llvm::SExtInst* sextInst) {}
void TransferVisitor::handleZExtInst(llvm::ZExtInst* ZExtInst) {}
void TransferVisitor::handleOtherInstructions(llvm::Instruction* I) {}