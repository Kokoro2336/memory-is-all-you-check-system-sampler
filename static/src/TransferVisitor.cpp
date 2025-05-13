#include "TransferVisitor.h"
#include <llvm/IR/DerivedTypes.h>
#include <llvm/Support/Casting.h>
#include <algorithm>
#include "Checker.h"
#include "Log.h"
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/Instruction.h"
#include "llvm/IR/Instructions.h"
#include "utils.h"

using Value = llvm::Value;
using Function = llvm::Function;

namespace {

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
            LOG_ERROR("Unsupported binary operation");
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
            LOG_ERROR("Unsupported ICmp predicate");
            return CompareSymExpr::Op::Eq;  // Default case
    }
}

SymExprPtr GetAllocaInstSize(llvm::AllocaInst* allocInst, ProgramState& ps_) {
    // 尝试一：使用 getAllocationSizeInBits 获取确定大小
    auto size_opt = allocInst->getAllocationSizeInBits(ps_.DL);
    if (size_opt.has_value()) {
        LOG_DEBUG("Got alloca size from getAllocationSizeInBits: {} bits",
                  size_opt.value());
        return ps_.createConst(size_opt.value() / 8);
    }

    // 尝试二：手动计算分配大小
    llvm::Type* alloc_type = allocInst->getAllocatedType();
    uint64_t type_size = ps_.DL.getTypeAllocSize(alloc_type);
    SymExprPtr type_size_expr = ps_.createConst(type_size);

    // 获取数组元素数量（可能是动态的）
    llvm::Value* num_elements = allocInst->getArraySize();
    SymExprPtr num_elements_expr = ps_.value2SymExprOrNew(num_elements);

    // 计算总大小 = 类型大小 * 元素数量
    SymExprPtr total_size = ps_.createBinary(num_elements_expr, type_size_expr,
                                             BinarySymExpr::Op::Mul);

    LOG_DEBUG("AllocaInst size calculated: type={}, numElements={}", type_size,
              num_elements->getName().str());

    return total_size;
}

SymExprPtr GetGEPOffsetExpr(llvm::GetElementPtrInst* GepInst,
                            ProgramState& ps_) {
    llvm::Type* base_type = GepInst->getSourceElementType();
    llvm::Type* current_type = base_type;
    SymExprPtr s = ps_.createConst(0);

    if (GepInst->getNumIndices() == 1) {
        // 单个索引情况（通常是数组）
        auto* index = GepInst->getOperand(1);
        auto index_expr = ps_.value2SymExprOrNew(index);

        uint64_t type_size = ps_.DL.getTypeAllocSize(base_type);
        auto type_expr = ps_.createConst(type_size);
        auto offset_expr =
            ps_.createBinary(index_expr, type_expr, BinarySymExpr::Op::Mul);
        s = offset_expr;
    } else {
        for (unsigned i = 1; i < GepInst->getNumIndices(); i++) {
            auto* index = GepInst->getOperand(i + 1);
            auto index_expr = ps_.value2SymExprOrNew(index);

            if (auto* st = llvm::dyn_cast<llvm::StructType>(current_type)) {
                // 结构体类型：直接使用字段偏移量
                auto* index_ci = llvm::dyn_cast<llvm::ConstantInt>(index);
                if (!index_ci) {
                    LOG_ERROR("Struct type index is not a constant");
                    return nullptr;
                }
                unsigned field = index_ci->getZExtValue();
                uint64_t field_offset =
                    ps_.DL.getStructLayout(st)->getElementOffset(field);
                // 直接添加偏移量，不乘以索引
                s = ps_.createBinary(s, ps_.createConst(field_offset),
                                     BinarySymExpr::Op::Add);
            } else {
                // 数组或指针类型：计算 索引 * 元素大小
                llvm::Type* elem_type = llvm::GetElementPtrInst::getTypeAtIndex(
                    current_type, index);
                uint64_t elem_size = ps_.DL.getTypeAllocSize(elem_type);

                auto offset =
                    ps_.createBinary(index_expr, ps_.createConst(elem_size),
                                     BinarySymExpr::Op::Mul);
                s = ps_.createBinary(s, offset, BinarySymExpr::Op::Add);
            }
            // 更新当前类型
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
    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = ps_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = ps_.createConst(access_size);

    auto value_expr = ps_.value2SymExprOrNew(value);
    // check safety
    auto ptr_expr = ps_.envLookup(ptr);
    if (!ps_.checkStore(storeInst, ptr_expr, access_size_expr))
        return;
    // Store the value in the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr);
    ps_.storeBind(loc, value_expr);
}

void TransferVisitor::handleLoad(llvm::LoadInst* loadInst) {
    // value = *ptr;
    Value* ptr = loadInst->getPointerOperand();
    Value* value = loadInst;

    auto ptr_expr = ps_.envLookup(ptr);

    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = ps_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = ps_.createConst(access_size);

    if (!ps_.checkLoad(loadInst, ptr_expr, access_size_expr))
        return;
    // Load the value from the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr);
    auto loc_expr = ps_.storeLookup(loc);
    if (!loc_expr) {
        CheckerResult result =
            CheckerResult::Error("Load from uninitialized memory", loadInst);
        result.report();
        ps_.addCheckerResult(std::move(result));
        // 给value绑定一个不确定的值
        loc_expr = ps_.value2SymExprOrNew(ptr);
        ps_.storeBind(loc, loc_expr);
        ps_.envBind(value, loc_expr);
        return;
    }
    // Bind the loaded value to the value variable
    ps_.envBind(value, loc_expr);
}

void TransferVisitor::handleCall(llvm::CallInst* callInst) {
    // Handle function calls
    Function* callee = callInst->getCalledFunction();
    if (!callee) {
        LOG_WARN("Indirect function call {}",
                 getInstructionWithDebugInfo(callInst));
        return;
    }
    if (callee->getName() == "malloc") {
        HandleMalloc(callInst);
    } else if (callee->getName() == "free") {
        HandleFree(callInst);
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

    // Unbind the region from the store
    if (!ps_.checkFree(callInst, ptr_expr, nullptr))
        return;
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    symbolic_region->setFreed();
}

void TransferVisitor::handleBinaryOperator(llvm::BinaryOperator* binOp) {
    // Handle binary operations
    Value* lhs = binOp->getOperand(0);
    Value* rhs = binOp->getOperand(1);
    auto lhs_expr = ps_.value2SymExprOrNew(lhs);
    auto rhs_expr = ps_.value2SymExprOrNew(rhs);

    BinarySymExpr::Op op = ConvertBinaryOp(binOp->getOpcode());
    auto result_expr = ps_.createBinary(lhs_expr, rhs_expr, op);
    ps_.envBind(binOp, result_expr);
}

void TransferVisitor::handleICmpInst(llvm::ICmpInst* icmpInst) {
    // Handle integer comparisons
    Value* lhs = icmpInst->getOperand(0);
    Value* rhs = icmpInst->getOperand(1);
    auto lhs_expr = ps_.value2SymExprOrNew(lhs);
    auto rhs_expr = ps_.value2SymExprOrNew(rhs);

    CompareSymExpr::Op op = ConvertICmpPredicate(icmpInst->getPredicate());
    auto result_expr = ps_.createCompare(lhs_expr, rhs_expr, op);
    ps_.envBind(icmpInst, result_expr);
}

void TransferVisitor::handleAllocaInst(llvm::AllocaInst* allocInst) {
    auto size_expr = GetAllocaInstSize(allocInst, ps_);
    LOG_DEBUG("[handleAllocaInst] alloc size is : {}", size_expr->toString());
    auto region = ps_.createVarRegion(allocInst, size_expr);
    auto loc_expr = ps_.createLoc(region);
    // Bind the loc to the environment
    ps_.envBind(allocInst, loc_expr);
}

void TransferVisitor::handleGetElementPtrInst(
    llvm::GetElementPtrInst* GepInst) {
    // Get Offset
    auto offset_expr = GetGEPOffsetExpr(GepInst, ps_);
    if (!offset_expr) {
        return;
    }
    LOG_DEBUG("[handleGetElementPtrInst] offset is : {}",
              offset_expr->toString());

    // Get the base pointer
    auto* ptr = GepInst->getPointerOperand();
    auto ptr_expr = ps_.envLookup(ptr);
    if (!ps_.checkPtr(GepInst, ptr_expr, BaseFlag))
        return;

    bool use_base_pointer = false;

    // 检查是否为零偏移
    if (auto const_expr =
            std::dynamic_pointer_cast<ConstSymExpr>(offset_expr)) {
        if (const_expr->getValue() == 0) {
            // TODO(qiuy) 这里需要完善use_base_pointer的检测逻辑，这里暂时选择只要是offset = 0就使用基指针
            use_base_pointer = true;
        }
    }

    if (use_base_pointer) {
        // GEP可能出现索引出base_ptr的情况
        LOG_DEBUG(
            "[handleGetElementPtrInst] Using base pointer for zero offset");
        ps_.envBind(GepInst, ptr_expr);
        return;
    }

    auto base_loc = getLocFromPtr(ptr_expr);
    uint64_t element_size =
        ps_.DL.getTypeStoreSize(GepInst->getResultElementType());
    auto size_expr = ps_.createConst(element_size);
    auto element_region =
        ps_.createElementRegion(base_loc, offset_expr, size_expr);

    // 创建新的位置表达式并绑定
    auto loc_expr = ps_.createLoc(element_region);
    ps_.envBind(GepInst, loc_expr);
}
void TransferVisitor::handleSExtInst(llvm::SExtInst* sextInst) {
    // Handle sign extension
    Value* operand = sextInst->getOperand(0);
    auto operand_expr = ps_.value2SymExprOrNew(operand);
    auto result_expr = ps_.createBinary(operand_expr, ps_.createConst(0),
                                        BinarySymExpr::Op::Add);
    ps_.envBind(sextInst, result_expr);
}
void TransferVisitor::handleZExtInst(llvm::ZExtInst* ZExtInst) {
    // Handle zero extension
    Value* operand = ZExtInst->getOperand(0);
    auto operand_expr = ps_.value2SymExprOrNew(operand);
    auto result_expr = ps_.createBinary(operand_expr, ps_.createConst(0),
                                        BinarySymExpr::Op::Add);
    ps_.envBind(ZExtInst, result_expr);
}
void TransferVisitor::handleOtherInstructions(llvm::Instruction* I) {
    // Handle other instructions
    // For now, we just ignore them
    LOG_WARN("Ignoring instruction: {}" + getInstructionWithDebugInfo(I));
}