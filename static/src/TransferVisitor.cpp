#include "TransferVisitor.h"
#include <llvm/IR/Constants.h>
#include <llvm/IR/DerivedTypes.h>
#include <llvm/IR/Type.h>
#include <llvm/Support/Casting.h>
#include <memory>
#include "CheckResult.h"
#include "Checker.h"
#include "InstructionStateManager.h"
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
        case llvm::ICmpInst::ICMP_ULT:
            return CompareSymExpr::Op::Lt;
        case llvm::ICmpInst::ICMP_SGT:
        case llvm::ICmpInst::ICMP_UGT:
            return CompareSymExpr::Op::Gt;
        case llvm::ICmpInst::ICMP_SLE:
        case llvm::ICmpInst::ICMP_ULE:
            return CompareSymExpr::Op::Le;
        case llvm::ICmpInst::ICMP_SGE:
        case llvm::ICmpInst::ICMP_UGE:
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
        return ProgramState::createConst(size_opt.value() / 8);
    }

    // 尝试二：手动计算分配大小
    llvm::Type* alloc_type = allocInst->getAllocatedType();
    uint64_t type_size = ps_.DL.getTypeAllocSize(alloc_type);
    SymExprPtr type_size_expr = ProgramState::createConst(type_size);

    // 获取数组元素数量（可能是动态的）
    llvm::Value* num_elements = allocInst->getArraySize();
    SymExprPtr num_elements_expr = ps_.value2SymExprOrNew(num_elements);

    // 计算总大小 = 类型大小 * 元素数量
    SymExprPtr total_size = ProgramState::createBinary(
        num_elements_expr, type_size_expr, BinarySymExpr::Op::Mul);

    LOG_DEBUG("AllocaInst size calculated: type={}, numElements={}", type_size,
              num_elements->getName().str());

    return total_size;
}

SymExprPtr GetGEPOffsetExpr(llvm::GetElementPtrInst* GepInst,
                            ProgramState& ps_) {
    llvm::Type* base_type = GepInst->getSourceElementType();
    llvm::Type* current_type = base_type;
    SymExprPtr s = ProgramState::createConst(0);

    if (GepInst->getNumIndices() == 1) {
        // 单个索引情况（通常是数组）
        auto* index = GepInst->getOperand(1);
        auto index_expr = ps_.value2SymExprOrNew(index);

        uint64_t type_size = ps_.DL.getTypeAllocSize(base_type);
        auto type_expr = ProgramState::createConst(type_size);
        auto offset_expr = ProgramState::createBinary(index_expr, type_expr,
                                                      BinarySymExpr::Op::Mul);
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
                s = ProgramState::createBinary(
                    s, ProgramState::createConst(field_offset),
                    BinarySymExpr::Op::Add);
            } else {
                // 数组或指针类型：计算 索引 * 元素大小
                llvm::Type* elem_type = llvm::GetElementPtrInst::getTypeAtIndex(
                    current_type, index);
                uint64_t elem_size = ps_.DL.getTypeAllocSize(elem_type);

                auto offset = ProgramState::createBinary(
                    index_expr, ProgramState::createConst(elem_size),
                    BinarySymExpr::Op::Mul);
                s = ProgramState::createBinary(s, offset,
                                               BinarySymExpr::Op::Add);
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
    // 记录Store指令的执行
    RecordEXE(storeInst);
    // *ptr = value;
    Value* ptr = storeInst->getPointerOperand();
    Value* value = storeInst->getValueOperand();
    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = ps_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = ProgramState::createConst(access_size);

    SymExprPtr value_expr = nullptr;
    // check safety
    auto ptr_expr = ps_.envLookup(ptr);
    if (!PtrChecker::checkStorePtr(ps_, ptr_expr, storeInst, access_size_expr))
        return;
    // 如果value为ptr null,则绑定的值为一个没有MemoryRegion的LocSymexpr
    if (llvm::isa<llvm::ConstantPointerNull>(value)) {
        LOG_WARN("[handleStore] Store null pointer to {}",
                 getInstructionWithDebugInfo(storeInst));
        value_expr = ProgramState::createLoc(nullptr);
    } else {
        // 否则正常绑定
        value_expr = ps_.value2SymExprOrNew(value);
        if (!value_expr) {
            LOG_ERROR("Failed to convert value to SymExpr: {}",
                      getInstructionWithDebugInfo(storeInst));
            return;
        }
    }
    auto loc = getLocFromPtr(ptr_expr);
    ps_.storeBind(loc, value_expr);
}

void TransferVisitor::handleLoad(llvm::LoadInst* loadInst) {
    // 记录Load指令的执行
    RecordEXE(loadInst);
    // value = *ptr;
    Value* ptr = loadInst->getPointerOperand();
    Value* value = loadInst;

    auto ptr_expr = ps_.envLookup(ptr);

    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = ps_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = ProgramState::createConst(access_size);

    if (!PtrChecker::checkLoadPtr(ps_, ptr_expr, loadInst, access_size_expr))
        return;
    // Load the value from the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr);
    auto loc_expr = ps_.storeLookup(loc);
    if (!loc_expr) {
        CheckerResult result =
            CheckerResult::GenWarning(Error::LoadFromUninitializedMemory);
        RecordResult(loadInst, result);
        LOG_INFO("[handleLoad] Load from uninitialized memory at {}",
                 getInstructionWithDebugInfo(loadInst));
        // 给value绑定一个不确定的值
        loc_expr = ps_.value2SymExprOrNew(ptr);
        ps_.storeBind(loc, loc_expr);
        ps_.envBind(value, loc_expr);
        return;
    }
    // Bind the loaded value to the value variable
    ps_.envBind(value, loc_expr);
}

void TransferVisitor::handleBinaryOperator(llvm::BinaryOperator* binOp) {
    // Handle binary operations
    Value* lhs = binOp->getOperand(0);
    Value* rhs = binOp->getOperand(1);
    auto lhs_expr = ps_.value2SymExprOrNew(lhs);
    auto rhs_expr = ps_.value2SymExprOrNew(rhs);

    BinarySymExpr::Op op = ConvertBinaryOp(binOp->getOpcode());
    auto result_expr = ProgramState::createBinary(lhs_expr, rhs_expr, op);
    ps_.envBind(binOp, result_expr);
}

void TransferVisitor::handleICmpInst(llvm::ICmpInst* icmpInst) {
    // Handle integer comparisons
    Value* lhs = icmpInst->getOperand(0);
    Value* rhs = icmpInst->getOperand(1);
    CompareSymExpr::Op op = ConvertICmpPredicate(icmpInst->getPredicate());

    auto lhs_expr = ps_.value2SymExprOrNew(lhs);
    auto rhs_expr = ps_.value2SymExprOrNew(rhs);

    auto result_expr = ProgramState::createCompare(lhs_expr, rhs_expr, op);
    LOG_INFO("[handleICmpInst] ICmp result: {}", result_expr->toString());
    ps_.envBind(icmpInst, result_expr);
}

void TransferVisitor::handleAllocaInst(llvm::AllocaInst* allocInst) {
    auto size_expr = GetAllocaInstSize(allocInst, ps_);
    LOG_DEBUG("[handleAllocaInst] alloc size is : {}", size_expr->toString());
    auto region = ps_.createVarRegion(allocInst, size_expr);
    auto loc_expr = ProgramState::createLoc(region);
    // Bind the loc to the environment
    ps_.envBind(allocInst, loc_expr);
}

void TransferVisitor::handleGetElementPtrInst(
    llvm::GetElementPtrInst* GepInst) {
    // 记录GetElementPtrInst指令的执行
    RecordEXE(GepInst);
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
    if (!PtrChecker::checkPointer(ps_, ptr_expr, BaseFlag, GepInst))
        return;

    // Get the base location
    auto base_loc = getLocFromPtr(ptr_expr);
    auto base_size = base_loc->size;
    auto* base_type = GepInst->getSourceElementType();

    auto gep_base_size =
        ps_.DL.getTypeStoreSize(base_type);  // 获取GEP基类型的大小
    uint64_t element_size = ps_.DL.getTypeStoreSize(
        GepInst->getResultElementType());  // 获取GEP返回类型的大小

    ElementRegion::ElementKind element_kind =
        ElementRegion::ElementKind::ArrayElement;
    if (llvm::dyn_cast<llvm::StructType>(base_type)) {
        // 结构体的元素
        element_kind = ElementRegion::ElementKind::StructElement;
    } else {
        // 数组的元素
        element_kind = ElementRegion::ElementKind::ArrayElement;
    }
    // 检查是否为零偏移
    if (auto const_expr =
            std::dynamic_pointer_cast<ConstSymExpr>(offset_expr)) {
        if (const_expr->getValue() == 0) {
            // 如果base_loc的大小为常数且等于GEP基类型的大小，选择使用基指针
            if (base_size->is<ConstSymExpr>() &&
                std::dynamic_pointer_cast<ConstSymExpr>(base_size)
                        ->getValue() == static_cast<ConstType>(gep_base_size)) {
                // 使用基指针
                LOG_DEBUG(
                    "[handleGetElementPtrInst] Using base pointer for zero "
                    "offset");
                base_loc->elementKind = element_kind;
                ps_.envBind(GepInst, ptr_expr);
                return;
            }
            // 使用第零个元素，且size为GEP基类型的大小
            LOG_DEBUG(
                "[handleGetElementPtrInst] Zero offset, using the first "
                "element with size: {}",
                gep_base_size);
            element_size = gep_base_size;
        }
    }

    auto size_expr = ProgramState::createConst(element_size);
    auto element_region =
        ps_.createElementRegion(base_loc, offset_expr, size_expr, element_kind);
    // 创建新的位置表达式并绑定
    auto loc_expr = ProgramState::createLoc(element_region);
    ps_.envBind(GepInst, loc_expr);
}
void TransferVisitor::handleSExtInst(llvm::SExtInst* sextInst) {
    // Handle sign extension
    Value* operand = sextInst->getOperand(0);
    auto operand_expr = ps_.value2SymExprOrNew(operand);
    auto result_expr = ProgramState::createBinary(
        operand_expr, ProgramState::createConst(0), BinarySymExpr::Op::Add);
    ps_.envBind(sextInst, result_expr);
}
void TransferVisitor::handleZExtInst(llvm::ZExtInst* ZExtInst) {
    // Handle zero extension
    Value* operand = ZExtInst->getOperand(0);
    auto operand_expr = ps_.value2SymExprOrNew(operand);
    auto result_expr = ProgramState::createBinary(
        operand_expr, ProgramState::createConst(0), BinarySymExpr::Op::Add);
    ps_.envBind(ZExtInst, result_expr);
}
void TransferVisitor::handleOtherInstructions(llvm::Instruction* I) {
    // Handle other instructions
    // For now, we just ignore them
    LOG_WARN("Ignoring instruction: {}" + getInstructionWithDebugInfo(I));
}
void TransferVisitor::handleTruncInst(llvm::TruncInst* truncInst) {
    // Return the same value as the operand
    Value* operand = truncInst->getOperand(0);
    auto operand_expr = ps_.value2SymExprOrNew(operand);
    ps_.envBind(truncInst, operand_expr);
}