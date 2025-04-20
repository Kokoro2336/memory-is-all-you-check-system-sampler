#include "TransferVisitor.h"
#include <llvm/IR/DerivedTypes.h>
#include <llvm/Support/Casting.h>
#include <cstdint>
#include <memory>
#include "MemoryRegion.h"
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

BinarySymExpr::Op ConvertBinaryOp(llvm::Instruction::BinaryOps op) {
    switch (op) {
        case llvm::Instruction::Add:
            return BinarySymExpr::Op::Add;
        case llvm::Instruction::Sub:
            return BinarySymExpr::Op::Sub;
        case llvm::Instruction::Mul:
            return BinarySymExpr::Op::Mul;
        case llvm::Instruction::UDiv:
            return BinarySymExpr::Op::Div;
        default:
            ERROR("Unsupported binary operation");
            return BinarySymExpr::Op::Add;  // Default case
    }
}

CompareSymExpr::Op ConvertICmpPredicate(llvm::ICmpInst::Predicate pred) {
    switch (pred) {
        case llvm::ICmpInst::ICMP_EQ:
            return CompareSymExpr::Op::Eq;
        case llvm::ICmpInst::ICMP_NE:
            return CompareSymExpr::Op::Ne;
        case llvm::ICmpInst::ICMP_SLT:
            return CompareSymExpr::Op::Lt;
        case llvm::ICmpInst::ICMP_SGT:
            return CompareSymExpr::Op::Gt;
        case llvm::ICmpInst::ICMP_SLE:
            return CompareSymExpr::Op::Le;
        case llvm::ICmpInst::ICMP_SGE:
            return CompareSymExpr::Op::Ge;
        default:
            ERROR("Unsupported comparison operation");
            return CompareSymExpr::Op::Eq;  // Default case
    }
}

template <typename PtrType>
bool isValueSafe(const PtrType& value_expr, llvm::Instruction* inst) {
    if (!value_expr) {
        ERROR("Value is not found in env(value is not initialized)" +
              getInstructionWithDebugInfo(inst));
        return false;
    }
    return true;
}

template <typename Target, typename PtrType>
inline decltype(auto) safeStaticPointerCast(const PtrType& ptr) {
    if (ptr->getKind() != Target::KindT) {
        ASSERT(0, "This ptr is not the correct kind .");
    }
    return std::static_pointer_cast<Target>(ptr);
}

template <typename Target, typename PtrType>
inline decltype(auto) safeStaticPointerCast(const PtrType& ptr,
                                            llvm::Instruction* inst) {
    if (ptr->getKind() != Target::KindT) {
        ASSERT(0, "This ptr is not the correct kind ." +
                      getInstructionWithDebugInfo(inst));
    }
    return std::static_pointer_cast<Target>(ptr);
}

inline decltype(auto) getLocFromPtr(const SymExprPtr& ptr) {
    return safeStaticPointerCast<LocSymExpr>(ptr)->getRegion();
}

inline decltype(auto) getLocFromPtr(const SymExprPtr& ptr,
                                    llvm::Instruction* inst) {
    return safeStaticPointerCast<LocSymExpr>(ptr, inst)->getRegion();
}

SymExprPtr GetGEPOffsetExpr(llvm::GetElementPtrInst* GepInst,
                            ProgramState& ps_) {
    llvm::Type* base_type = GepInst->getSourceElementType();
    llvm::Type* current_type = base_type;
    SymExprPtr s = ps_.createConst(0);

    if (GepInst->getNumIndices() == 1) {
        auto* index = GepInst->getOperand(1);
        auto index_expr = ps_.value2SymExpr(index);

        uint64_t type_size = ps_.DL.getTypeAllocSize(base_type);
        auto type_expr = ps_.createConst(type_size);
        auto offset_expr =
            ps_.createBinary(index_expr, type_expr, BinarySymExpr::Op::Mul);
        s = offset_expr;
    } else {
        for (unsigned i = 1; i < GepInst->getNumIndices(); i++) {
            auto* index = GepInst->getOperand(i);
            auto index_expr = ps_.value2SymExpr(index);
            uint64_t type_size = 0;
            if (auto* st = llvm::dyn_cast<llvm::StructType>(current_type)) {
                auto* index_ci = llvm::dyn_cast<llvm::ConstantInt>(index);
                ASSERT(index_ci, "Index should be constant int");
                unsigned field = index_ci->getZExtValue();
                type_size = ps_.DL.getStructLayout(st)->getElementOffset(field);
            } else {
                llvm::Type* elem_type = llvm::GetElementPtrInst::getTypeAtIndex(
                    current_type, index);
                type_size = ps_.DL.getTypeAllocSize(elem_type);
            }
            auto new_ptr = ps_.createBinary(
                index_expr, ps_.createConst(type_size), BinarySymExpr::Op::Mul);
            s = ps_.createBinary(s, new_ptr, BinarySymExpr::Op::Add);
            current_type =
                llvm::GetElementPtrInst::getTypeAtIndex(current_type, index);
        }
    }
    return s;
}
}  // namespace

void TransferVisitor::handleStore(llvm::StoreInst* storeInst) {
    // *ptr = value;
    Value* ptr = storeInst->getPointerOperand();
    Value* value = storeInst->getValueOperand();
    auto value_expr = ps_.value2SymExpr(value);
    // check safety
    auto ptr_expr = ps_.envLookup(ptr);

    if (!isValueSafe(ptr_expr, storeInst) ||
        !isValueSafe(value_expr, storeInst)) {
        return;
    }
    // checker.checkPtrUse(ptr_expr);
    // Store the value in the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr, storeInst);
    ps_.storeBind(loc, value_expr);
}

void TransferVisitor::handleLoad(llvm::LoadInst* loadInst) {
    // value = *ptr;
    Value* ptr = loadInst->getPointerOperand();
    Value* value = loadInst;

    auto ptr_expr = ps_.envLookup(ptr);
    if (!isValueSafe(ptr_expr, loadInst)) {
        return;
    }
    // checker.checkPtrUse(ptr_expr);
    // Load the value from the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr, loadInst);
    auto loc_expr = ps_.storeLookup(loc);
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
    auto region = ps_.createSymbolicRegion(callInst, size_expr);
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
    if (!isValueSafe(ptr_expr, callInst)) {
        return;
    }
    // Unbind the region from the store
    auto loc = getLocFromPtr(ptr_expr, callInst);
    auto symbolic_region = safeStaticPointerCast<SymbolicRegion>(loc);
    if (symbolic_region->isFreed()) {
        ERROR("double free" + getInstructionWithDebugInfo(callInst));
        return;
    }
    symbolic_region->setFreed();
}

void TransferVisitor::handleBinaryOperator(llvm::BinaryOperator* binOp) {
    // Handle binary operations
    Value* lhs = binOp->getOperand(0);
    Value* rhs = binOp->getOperand(1);
    auto lhs_expr = ps_.value2SymExpr(lhs);
    auto rhs_expr = ps_.value2SymExpr(rhs);
    if (!isValueSafe(lhs_expr, binOp) || !isValueSafe(rhs_expr, binOp))
        return;

    BinarySymExpr::Op op = ConvertBinaryOp(binOp->getOpcode());
    auto result_expr = ps_.createBinary(lhs_expr, rhs_expr, op);
    ps_.envBind(binOp, result_expr);
}

void TransferVisitor::handleICmpInst(llvm::ICmpInst* icmpInst) {
    // Handle integer comparisons
    Value* lhs = icmpInst->getOperand(0);
    Value* rhs = icmpInst->getOperand(1);
    auto lhs_expr = ps_.value2SymExpr(lhs);
    auto rhs_expr = ps_.value2SymExpr(rhs);

    CompareSymExpr::Op op = ConvertICmpPredicate(icmpInst->getPredicate());
    auto result_expr = ps_.createCompare(lhs_expr, rhs_expr, op);
    ps_.envBind(icmpInst, result_expr);
}

void TransferVisitor::handleAllocaInst(llvm::AllocaInst* allocInst) {
    auto* array_size = allocInst->getArraySize();
    auto size_expr = ps_.value2SymExpr(array_size);
    auto region = ps_.createVarRegion(allocInst, size_expr);
    auto loc_expr = ps_.createLoc(region);
    // Bind the loc to the environment
    ps_.envBind(allocInst, loc_expr);
}

void TransferVisitor::handleGetElementPtrInst(
    llvm::GetElementPtrInst* GepInst) {
    // Get Offset
    auto offset_expr = GetGEPOffsetExpr(GepInst, ps_);
    // Get the base pointer
    auto* ptr = GepInst->getPointerOperand();
    auto ptr_expr = ps_.envLookup(ptr);
    if (!isValueSafe(ptr_expr, GepInst)) {
        return;
    }
    auto base_loc = getLocFromPtr(ptr_expr, GepInst);
    // Create a new region for the GEP
    auto element_region =
        ps_.createElementRegion(base_loc, offset_expr, ps_.createConst(0));
    // Create a new LocSymExpr for the GEP
    auto loc_expr = ps_.createLoc(element_region);
    // Bind the loc to the environment
    ps_.envBind(GepInst, loc_expr);
}
void TransferVisitor::handleSExtInst(llvm::SExtInst* sextInst) {
    // Handle sign extension
    Value* operand = sextInst->getOperand(0);
    auto operand_expr = ps_.envLookup(operand);
    if (!isValueSafe(operand_expr, sextInst)) {
        return;
    }
    auto result_expr = ps_.createBinary(operand_expr, ps_.createConst(0),
                                        BinarySymExpr::Op::Add);
    ps_.envBind(sextInst, result_expr);
}
void TransferVisitor::handleZExtInst(llvm::ZExtInst* ZExtInst) {
    // Handle zero extension
    Value* operand = ZExtInst->getOperand(0);
    auto operand_expr = ps_.envLookup(operand);
    if (!isValueSafe(operand_expr, ZExtInst)) {
        return;
    }
    auto result_expr = ps_.createBinary(operand_expr, ps_.createConst(0),
                                        BinarySymExpr::Op::Add);
    ps_.envBind(ZExtInst, result_expr);
}
void TransferVisitor::handleOtherInstructions(llvm::Instruction* I) {
    // Handle other instructions
    // For now, we just ignore them
    WARN("Ignoring instruction: " + getInstructionWithDebugInfo(I));
}