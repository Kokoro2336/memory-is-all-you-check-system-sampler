#include "TransferVisitor.h"
#include <llvm/IR/Constants.h>
#include <llvm/IR/DerivedTypes.h>
#include <llvm/IR/Type.h>
#include <llvm/Support/Casting.h>
#include <algorithm>
#include <memory>
#include "AnalysisManger.h"
#include "CheckResult.h"
#include "Checker.h"
#include "ExprEngine.h"
#include "InstructionStateManager.h"
#include "LibFunc.h"
#include "Log.h"
#include "MemRegionManager.h"
#include "MemoryRegion.h"
#include "ProgramState.h"
#include "Solver.h"
#include "SymExpr.h"
#include "SymExprManager.h"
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
        case llvm::Instruction::SDiv:
            return BinarySymExpr::Op::Div;
        case llvm::Instruction::URem:
        case llvm::Instruction::SRem:
            return BinarySymExpr::Op::Mod;
        case llvm::Instruction::And:
            return BinarySymExpr::Op::And;
        case llvm::Instruction::Or:
            return BinarySymExpr::Op::Or;
        case llvm::Instruction::Xor:
            return BinarySymExpr::Op::Xor;
        case llvm::Instruction::Shl:
            return BinarySymExpr::Op::Shl;
        case llvm::Instruction::LShr:
            return BinarySymExpr::Op::LShr;
        case llvm::Instruction::AShr:
            return BinarySymExpr::Op::AShr;  // AShr treated as logical shift
        default:
            LOG_ERROR("Unsupported binary operation: {}", op);
            return BinarySymExpr::Op::Add;  // Default case, should not happen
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
void handlePHINodes(ProgramState::ProgramStatePtr& state,
                    llvm::BasicBlock* pred, llvm::BasicBlock* succ) {
    // 处理PHI节点
    for (auto& i : *succ) {
        auto* phi = llvm::dyn_cast<llvm::PHINode>(&i);
        if (!phi)
            // PHI一般在基本块的开头
            break;
        llvm::Value* incoming_value = phi->getIncomingValueForBlock(pred);
        auto incoming_value_sym = state->value2SymExprOrNew(incoming_value);
        LOG_INFO("Handle PHI Node : {} in block {} get value {}",
                 getInstructionWithDebugInfo(phi), succ->getName().str(),
                 incoming_value_sym->toString());
        state->envBind(phi, incoming_value_sym);
    }
}

SymExprPtr GetAllocaInstSize(llvm::AllocaInst* allocInst, llvm::DataLayout& DL,
                             ProgramState& ps_) {
    // 尝试一：使用 getAllocationSizeInBits 获取确定大小
    auto size_opt = allocInst->getAllocationSizeInBits(DL);
    if (size_opt.has_value()) {
        LOG_DEBUG("Got alloca size from getAllocationSizeInBits: {} bits",
                  size_opt.value());
        return createConst(size_opt.value() / 8);
    }

    // 尝试二：手动计算分配大小
    llvm::Type* alloc_type = allocInst->getAllocatedType();
    uint64_t type_size = DL.getTypeAllocSize(alloc_type);
    SymExprPtr type_size_expr = createConst(type_size);

    // 获取数组元素数量（可能是动态的）
    llvm::Value* num_elements = allocInst->getArraySize();
    SymExprPtr num_elements_expr = ps_.value2SymExprOrNew(num_elements);

    // 计算总大小 = 类型大小 * 元素数量
    SymExprPtr total_size =
        createBinary(num_elements_expr, type_size_expr, BinarySymExpr::Op::Mul);

    LOG_DEBUG("AllocaInst size calculated: type={}, numElements={}", type_size,
              num_elements->getName().str());

    return total_size;
}

SymExprPtr GetGEPOffsetExpr(llvm::GetElementPtrInst* GepInst,
                            llvm::DataLayout& DL, ProgramState& ps_) {
    llvm::Type* base_type = GepInst->getSourceElementType();
    llvm::Type* current_type = base_type;
    SymExprPtr s = createConst(0);

    if (GepInst->getNumIndices() == 1) {
        // 单个索引情况（通常是数组）
        auto* index = GepInst->getOperand(1);
        auto index_expr = ps_.value2SymExprOrNew(index);

        uint64_t type_size = DL.getTypeAllocSize(base_type);
        auto type_expr = createConst(type_size);
        auto offset_expr =
            createBinary(index_expr, type_expr, BinarySymExpr::Op::Mul);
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
                    DL.getStructLayout(st)->getElementOffset(field);
                // 直接添加偏移量，不乘以索引
                s = createBinary(s, createConst(field_offset),
                                 BinarySymExpr::Op::Add);
            } else {
                // 数组或指针类型：计算 索引 * 元素大小
                llvm::Type* elem_type = llvm::GetElementPtrInst::getTypeAtIndex(
                    current_type, index);
                uint64_t elem_size = DL.getTypeAllocSize(elem_type);

                auto offset = createBinary(index_expr, createConst(elem_size),
                                           BinarySymExpr::Op::Mul);
                s = createBinary(s, offset, BinarySymExpr::Op::Add);
            }
            // 更新当前类型
            current_type =
                llvm::GetElementPtrInst::getTypeAtIndex(current_type, index);
        }
    }
    return s;
}
}  // namespace

void TransferVisitor::visitStoreInst(llvm::StoreInst& i) {
    // 记录Store指令的执行
    auto* store_inst = &i;
    RecordEXE(store_inst);
    // *ptr = value;
    Value* ptr = store_inst->getPointerOperand();
    Value* value = store_inst->getValueOperand();
    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = exprEngine_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = createConst(access_size);

    SymExprPtr value_expr = nullptr;
    // check safety
    auto ptr_expr = ps_->envLookup(ptr);
    auto ptr_exp = std::dynamic_pointer_cast<LocSymExpr>(ptr_expr);

    if (!ptr_exp) {
        LOG_ERROR("Pointer expression is not a LocSymExpr: {}",
                  getInstructionWithDebugInfo(store_inst));
        return;
    }

    // switch (ptr_exp->state) {
    //     [[likely]] case LocSymExpr::State::CONFIRMED:
    //         break;
    //     case LocSymExpr::State::UNKNOWN:
    //         // 报告一个可能为空的错误
    //         RecordResult(store_inst,
    //                      CheckerResult::GenWarning(Error::NullPtrDereference));
    //         [[fallthrough]];
    //     case LocSymExpr::State::NOTNULL:
    //         // 第一次Store,我们延迟初始化这个指针，并且认为这个指针指向的地址大小就是本次访问的大小
    //         LOG_DEBUG("Store to unknown pointer: {}",
    //                   getInstructionWithDebugInfo(store_inst));
    //         // 创建一个新的内存区域
    //         auto region = createSymbolicRegion(nullptr, access_size_expr);
    //         // 创建一个确定的指针
    //         auto new_ptr_expr = createLoc(region, LocSymExpr::State::CONFIRMED);
    //         // 绑定到环境
    //         ps_->envBind(ptr, new_ptr_expr);
    //         ptr_expr = new_ptr_expr;  // 更新指针表达式
    //         // 跳过检查
    //         goto bind;
    // }

    if (!PtrChecker::checkStorePtr(*ps_, exprEngine_.getSolver(), ptr_expr,
                                   store_inst, access_size_expr))
        return;
    // 如果value为ptr null,则绑定的值为一个没有MemoryRegion的LocSymexpr
    // bind:
    if (llvm::isa<llvm::ConstantPointerNull>(value)) {
        LOG_WARN("[handleStore] Store null pointer to {}",
                 getInstructionWithDebugInfo(store_inst));
        value_expr = createLoc(nullptr);
    } else {
        // 否则正常绑定
        value_expr = ps_->value2SymExprOrNew(value);
        if (!value_expr) {
            LOG_ERROR("Failed to convert value to SymExpr: {}",
                      getInstructionWithDebugInfo(store_inst));
            return;
        }
    }
    auto loc = getLocFromPtr(ptr_expr);
    ps_->storeBind(loc, value_expr);
}

void TransferVisitor::visitLoadInst(llvm::LoadInst& i) {
    auto* load_inst = &i;
    // 记录Load指令的执行
    RecordEXE(load_inst);
    // value = *ptr;
    Value* ptr = load_inst->getPointerOperand();
    Value* value = load_inst;

    auto ptr_expr = ps_->envLookup(ptr);

    // access size
    llvm::Type* value_type = value->getType();
    uint64_t access_size = exprEngine_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = createConst(access_size);

    // 检查指针的有效性
    auto ptr_exp = std::dynamic_pointer_cast<LocSymExpr>(ptr_expr);

    if (!ptr_exp) {
        LOG_ERROR("Pointer expression is not a LocSymExpr: {}",
                  getInstructionWithDebugInfo(load_inst));
        return;
    }

    // switch (ptr_exp->state) {
    //     [[likely]] case LocSymExpr::State::CONFIRMED:
    //         break;
    //     case LocSymExpr::State::UNKNOWN:
    //         // 报告一个可能为空的错误
    //         RecordResult(load_inst,
    //                      CheckerResult::GenWarning(Error::NullPtrDereference));
    //         [[fallthrough]];
    //     case LocSymExpr::State::NOTNULL:
    //         // 第一次Load,我们延迟初始化这个指针，并且认为这个指针指向的地址大小就是本次访问的大小
    //         LOG_DEBUG("Load from unknown pointer: {}",
    //                   getInstructionWithDebugInfo(load_inst));
    //         // 创建一个新的内存区域
    //         auto region = createSymbolicRegion(nullptr, access_size_expr);
    //         // 创建一个确定的指针
    //         auto new_ptr_expr = createLoc(region, LocSymExpr::State::CONFIRMED);
    //         // 绑定到环境
    //         ps_->envBind(ptr, new_ptr_expr);
    //         ptr_expr = new_ptr_expr;  // 更新指针表达式
    //         // 跳过检查
    //         goto load;
    // }

    if (!PtrChecker::checkLoadPtr(*ps_, exprEngine_.getSolver(), ptr_expr,
                                  load_inst, access_size_expr))
        return;
    // load:
    // Load the value from the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr);
    auto loc_expr = ps_->storeLookup(loc);
    if (!loc_expr) {
        CheckerResult result =
            CheckerResult::GenWarning(Error::LoadFromUninitializedMemory);
        RecordResult(load_inst, result);
        LOG_INFO("[handleLoad] Load from uninitialized memory at {}",
                 getInstructionWithDebugInfo(load_inst));
        if (llvm::isa<llvm::PointerType>(value_type)) {
            // 如果value是指针，绑定一个不确定的指针类型，并给这个指针绑定一个最小区域
            LOG_INFO("[handleLoad] Bind uninitialized pointer to {}",
                     getInstructionWithDebugInfo(load_inst));
            auto region = createSymbolicRegion(nullptr, createConst(1));
            loc_expr = createLoc(region, LocSymExpr::State::UNKNOWN);
            ps_->storeBind(loc, loc_expr);
        } else {
            // 给value绑定一个不确定的值
            loc_expr = createVar(load_inst);
            ps_->storeBind(loc, loc_expr);
        }
    }
    // Bind the loaded value to the value variable
    ps_->envBind(value, loc_expr);
}

void TransferVisitor::visitBinaryOperator(llvm::BinaryOperator& i) {
    auto* bin_op = &i;
    // Handle binary operations
    Value* lhs = bin_op->getOperand(0);
    Value* rhs = bin_op->getOperand(1);
    auto lhs_expr = ps_->value2SymExprOrNew(lhs);
    auto rhs_expr = ps_->value2SymExprOrNew(rhs);

    BinarySymExpr::Op op = ConvertBinaryOp(bin_op->getOpcode());
    auto result_expr = createBinary(lhs_expr, rhs_expr, op);
    ps_->envBind(bin_op, result_expr);
}

void TransferVisitor::visitICmpInst(llvm::ICmpInst& i) {
    auto* icmp_inst = &i;
    // Handle integer comparisons
    Value* lhs = icmp_inst->getOperand(0);
    Value* rhs = icmp_inst->getOperand(1);
    CompareSymExpr::Op op = ConvertICmpPredicate(icmp_inst->getPredicate());

    auto lhs_expr = ps_->value2SymExprOrNew(lhs);
    auto rhs_expr = ps_->value2SymExprOrNew(rhs);

    auto result_expr = createCompare(lhs_expr, rhs_expr, op);
    LOG_INFO("[handleICmpInst] ICmp result: {}", result_expr->toString());
    ps_->envBind(icmp_inst, result_expr);
}

void TransferVisitor::visitAllocaInst(llvm::AllocaInst& i) {
    auto* alloc_inst = &i;
    auto size_expr = GetAllocaInstSize(alloc_inst, exprEngine_.DL, *ps_);
    LOG_DEBUG("[handleAllocaInst] alloc size is : {}", size_expr->toString());
    auto region = createVarRegion(alloc_inst, size_expr);
    auto loc_expr = createLoc(region);
    // Bind the loc to the environment
    ps_->envBind(alloc_inst, loc_expr);
}

void TransferVisitor::visitGetElementPtrInst(llvm::GetElementPtrInst& i) {
    auto* gep_inst = &i;
    // 记录GetElementPtrInst指令的执行
    RecordEXE(gep_inst);
    // Get Offset
    auto offset_expr = GetGEPOffsetExpr(gep_inst, exprEngine_.DL, *ps_);
    if (!offset_expr) {
        return;
    }
    LOG_DEBUG("[handleGetElementPtrInst] offset is : {}",
              offset_expr->toString());

    // Get the base pointer
    auto* ptr = gep_inst->getPointerOperand();
    auto ptr_expr = ps_->envLookup(ptr);
    // 检查是否为未知指针
    auto ptr_loc = std::dynamic_pointer_cast<LocSymExpr>(ptr_expr);
    if (!ptr_loc) {
        LOG_ERROR("Pointer expression is not a LocSymExpr: {}",
                  getInstructionWithDebugInfo(gep_inst));
        return;
    }

    // 处理未知指针状态
    // switch (ptr_loc->state) {
    //     case LocSymExpr::State::UNKNOWN:
    //         // 报告可能的空指针访问
    //         RecordResult(gep_inst,
    //                      CheckerResult::GenWarning(Error::NullPtrDereference));
    //         [[fallthrough]];
    //     case LocSymExpr::State::NOTNULL: {
    //         // 通过GEP操作确定指针状态 - 基于基类型大小
    //         LOG_DEBUG("GEP on unknown pointer: {}",
    //                   getInstructionWithDebugInfo(gep_inst));

    //         // 关键：使用GEP的基类型大小，而不是偏移量
    //         auto* base_type = gep_inst->getSourceElementType();
    //         uint64_t base_type_size =
    //             exprEngine_.DL.getTypeStoreSize(base_type);
    //         auto size_expr = createConst(base_type_size);

    //         // 创建一个新的确定内存区域
    //         auto region = createSymbolicRegion(nullptr, size_expr);
    //         LOG_INFO("bind pointer {} to new region with size {}",
    //                  ptr->getName().str(), size_expr->toString());

    //         // 创建确定的指针表达式
    //         auto new_ptr_expr = createLoc(region, LocSymExpr::State::CONFIRMED);

    //         // 更新原指针的绑定
    //         ps_->envBind(ptr, new_ptr_expr);
    //         ptr_expr = new_ptr_expr;  // 更新指针表达式

    //         // 现在按照确定指针处理GEP
    //         goto process_confirmed_pointer;
    //     }
    //     case LocSymExpr::State::CONFIRMED:
    //         // 正常的确定指针处理
    //         break;
    // }

    if (!PtrChecker::checkPointer(*ps_, exprEngine_.getSolver(), ptr_expr,
                                  BaseFlag, gep_inst))
        return;

    // process_confirmed_pointer:
    // Get the base location
    auto base_loc = getLocFromPtr(ptr_expr);
    auto base_size = base_loc->size;
    auto* base_type = gep_inst->getSourceElementType();

    auto gep_base_size =
        exprEngine_.DL.getTypeStoreSize(base_type);  // 获取GEP基类型的大小
    uint64_t element_size = exprEngine_.DL.getTypeStoreSize(
        gep_inst->getResultElementType());  // 获取GEP返回类型的大小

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
                LOG_DEBUG(
                    "[handleGetElementPtrInst] Using base pointer for zero "
                    "offset");
                base_loc->elementKind = element_kind;
                ps_->envBind(gep_inst, ptr_expr);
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

    auto size_expr = createConst(element_size);
    auto element_region = createElementRegion(base_loc, offset_expr, size_expr);
    // 创建新的位置表达式并绑定
    auto loc_expr = createLoc(element_region);
    ps_->envBind(gep_inst, loc_expr);
}
void TransferVisitor::visitSExtInst(llvm::SExtInst& i) {
    auto* sext_inst = &i;
    Value* operand = sext_inst->getOperand(0);
    auto operand_expr = ps_->value2SymExprOrNew(operand);
    ps_->envBind(sext_inst, operand_expr);
}
void TransferVisitor::visitZExtInst(llvm::ZExtInst& i) {
    auto* zext_inst = &i;
    Value* operand = zext_inst->getOperand(0);
    auto operand_expr = ps_->value2SymExprOrNew(operand);
    ps_->envBind(zext_inst, operand_expr);
}

void TransferVisitor::visitCallInst(llvm::CallInst& i) {
    auto* call = &i;

    auto* callee = call->getCalledFunction();
    if (!callee) {
        LOG_INFO("Handle indirect call : {}",
                 getInstructionWithDebugInfo(call));
        auto* called_operand = call->getCalledOperand();
        auto sym_expr = ps_->value2SymExprOrNew(called_operand);

        if (auto loc_expr = std::dynamic_pointer_cast<LocSymExpr>(sym_expr)) {
            if (auto func_region = std::dynamic_pointer_cast<FunctionRegion>(
                    loc_expr->getRegion())) {
                callee =
                    const_cast<llvm::Function*>(func_region->getFunction());
                LOG_INFO("Indirect call resolved to function: {}",
                         callee->getName().str());
            }
        }
        if (!callee) {
            LOG_ERROR(
                "Failed to resolve indirect call target. Analysis for this "
                "path stops.");
            return;
        }
    }
    if (callee->isDeclaration()) {
        // 处理声明/库函数调用
        LOG_INFO("Call to library function : {}", callee->getName().str());
        // 记录一次执行(这个指令可能出现内存问题)
        RecordEXE(call);
        // 使用函数模型处理库函数调用
        auto& model_manager = FunctionModelManager::getInstance();
        if (!model_manager.handleCall(call, currentItem_->getState(),
                                      exprEngine_)) {
            LOG_WARN("Handle unknown library function call : {}",
                     callee->getName().str());
        }
        return;  // 继续处理当前基本块
    }
    CLOG_INFO("Process inline call : {}", callee->getName().str());
    // 处理用户函数调用
    // 1) 克隆当前状态
    auto cs = currentItem_->callStack;
    if (std::ranges::find_if(cs, [&callee](const CallFrame& frame) {
            return frame.callInst->getCalledFunction() == callee;
        }) != cs.end()) {
        LOG_WARN("Recursive call detected, skipping inline analysis for {}",
                 callee->getName().str());
        return;  // 避免递归调用
    }
    // 创建一个全新的空状态
    auto callee_state = std::make_shared<ProgramState>(ps_);
    // 2) 绑定参数
    unsigned idx = 0;
    for (auto& formal : callee->args()) {
        auto* actual = call->getArgOperand(idx++);
        // 把父状态的实际参数绑定为子状态的实际参数
        auto actual_expr = ps_->value2SymExprOrNew(actual);
        callee_state->envBind(&formal, actual_expr);
        // 检测是否为指针
        if (actual_expr->is<LocSymExpr>()) {
            auto loc_expr = std::static_pointer_cast<LocSymExpr>(actual_expr);
            auto region = loc_expr->getRegion();
            if (region)
                callee_state->markEscaping(region);
        }
    }

    CallFrame frame;
    frame.callInst = call;
    frame.callState = WorkItemState(
        currentItem_->getBB(), std::next(call->getIterator()),
        currentItem_->getCurrFunc(), currentItem_->getLoopHeaderVisitCount());
    auto new_cs = cs;
    new_cs.push_back(frame);
    // 3) 内联分析
    auto* entry = &callee->getEntryBlock();
    exprEngine_.addWork(callee_state, new_cs, entry, callee, 0);
    // 会转移到其他地方，返回true，提醒调用者结束当前基本块的分析
    exit_item_ = true;  // 设置退出标志
}

void TransferVisitor::visitReturnInst(llvm::ReturnInst& i) {
    auto* ret = &i;
    ProgramState::ProgramStatePtr ps = currentItem_->state;
    if (currentItem_->callStack.empty()) {
        // 分析结束，检测内存泄漏
        PtrChecker::checkMemoryLeak(*ps);
        return;
    }
    // 1) 弹出调用帧
    auto frame = currentItem_->callStack.back();
    CLOG_INFO("Process return : {} ",
              frame.callInst->getFunction()->getName().str());
    currentItem_->callStack.pop_back();
    // 2) 获取返回值
    auto* ret_value = ret->getReturnValue();
    ps->cleanDeadSymbols(ret_value);
    auto new_state = ps->mergeToParent();
    if (ret_value) {
        new_state->envBind(frame.callInst, ps->value2SymExpr(ret_value));
    }
    // 4) 恢复状态
    exprEngine_.addWork(new_state, currentItem_->callStack, frame.callState);
}

void TransferVisitor::visitBranchInst(llvm::BranchInst& i) {
    auto* br = &i;
    auto& solver = exprEngine_.getSolver();
    if (br->isConditional()) {
        auto* true_block = br->getSuccessor(0);
        auto* false_block = br->getSuccessor(1);
        auto cond = ps_->value2SymExprOrNew(br->getCondition());

        if (cond->getKind() == SymExpr::Kind::Compare) {
            auto compare_expr = std::dynamic_pointer_cast<CompareSymExpr>(cond);
            auto true_sym = createCompare(compare_expr, true);
            auto false_sym = createCompare(compare_expr, false);
            bool unknown = true_sym->isUnknown() || false_sym->isUnknown();
            // 检查条件是否可行
            if (solver.checkFeasible(true_sym)) {
                LOG_INFO(
                    "[handleBranchInst] Choose True with CompareSymExpr {} in "
                    "branch add constraint {} to state",
                    cond->toString(), true_sym->toString());
                // 如果条件可行，创建新的状态并添加到工作列表
                auto true_state = ps_->addConstraint(true_sym);
                handlePHINodes(true_state, currentItem_->getBB(), true_block);
                exprEngine_.addWork(true_state, currentItem_->callStack,
                                    true_block, currentItem_->getCurrFunc(),
                                    getVisitCountWhenLeavingBasicBlock(
                                        *currentItem_, true_block, unknown));
            }
            if (solver.checkFeasible(false_sym)) {
                LOG_INFO(
                    "[handleBranchInst] Choose false with CompareSymExpr {} in "
                    "branch add constraint {} to state",
                    cond->toString(), false_sym->toString());
                // 如果条件可行，创建新的状态并添加到工作列表
                auto false_state = ps_->addConstraint(false_sym);
                handlePHINodes(false_state, currentItem_->getBB(), false_block);
                exprEngine_.addWork(false_state, currentItem_->callStack,
                                    false_block, currentItem_->getCurrFunc(),
                                    getVisitCountWhenLeavingBasicBlock(
                                        *currentItem_, false_block, unknown));
            }
        } else {
            // 不确定，直接添加两个分支
            LOG_INFO("[handleBranchInst] Uncertain condition {} in branch",
                     cond->toString());
            // 添加 true 分支
            auto true_state = std::make_shared<ProgramState>(*ps_);
            handlePHINodes(true_state, currentItem_->getBB(), true_block);
            exprEngine_.addWork(
                true_state, currentItem_->callStack, true_block,
                currentItem_->getCurrFunc(),
                getVisitCountWhenLeavingBasicBlock(*currentItem_, true_block));
            // 添加 false 分支
            auto false_state = std::make_shared<ProgramState>(*ps_);
            handlePHINodes(false_state, currentItem_->getBB(), false_block);
            exprEngine_.addWork(
                false_state, currentItem_->callStack, false_block,
                currentItem_->getCurrFunc(),
                getVisitCountWhenLeavingBasicBlock(*currentItem_, false_block));
        }
    } else {
        // 无条件分支
        auto* target_block = br->getSuccessor(0);
        handlePHINodes(ps_, currentItem_->getBB(), target_block);
        // 检查无条件分支是否离开循环
        exprEngine_.addWork(
            ps_, currentItem_->callStack, target_block,
            currentItem_->getCurrFunc(),
            getVisitCountWhenLeavingBasicBlock(*currentItem_, target_block));
    }
}
void TransferVisitor::visitSwitchInst(llvm::SwitchInst& i) {
    auto* sw = &i;
    auto& solver = exprEngine_.getSolver();
    auto* condition = sw->getCondition();
    auto cond_expr = currentItem_->state->value2SymExprOrNew(condition);
    // 为 default 分支创建一个状态，并预先添加所有 case 的不等约束
    // 遍历所有 case
    for (const auto& case_handle : sw->cases()) {
        auto* case_val_const = case_handle.getCaseValue();
        auto case_val_expr = createConst(case_val_const->getZExtValue());

        // 1. 处理 case 分支 (cond == case_val)
        auto case_cond =
            createCompare(cond_expr, case_val_expr, CompareSymExpr::Op::Eq);

        if (solver.checkFeasible(case_cond)) {
            // 如果 case 条件可行，创建新的状态并添加到工作列表
            auto case_state = ps_->addConstraint(case_cond);
            auto* case_bb = case_handle.getCaseSuccessor();
            handlePHINodes(case_state, currentItem_->getBB(), case_bb);
            exprEngine_.addWork(
                case_state, currentItem_->callStack, case_bb,
                currentItem_->getCurrFunc(),
                getVisitCountWhenLeavingBasicBlock(*currentItem_, case_bb));
            if (!case_cond->isUnknown()) {
                return;
            }
        }
    }
    // 3. 处理 default 分支
    auto default_state = std::make_shared<ProgramState>(*ps_);
    auto* default_bb = sw->getDefaultDest();
    handlePHINodes(default_state, currentItem_->getBB(), default_bb);
    exprEngine_.addWork(
        default_state, currentItem_->callStack, default_bb,
        currentItem_->getCurrFunc(),
        getVisitCountWhenLeavingBasicBlock(*currentItem_, default_bb));
}

void TransferVisitor::visitSelectInst(llvm::SelectInst& i) {
    auto* select_inst = &i;
    // 记录Select指令的执行
    RecordEXE(select_inst);
    // 处理选择指令
    Value* cond = select_inst->getCondition();
    Value* true_val = select_inst->getTrueValue();
    Value* false_val = select_inst->getFalseValue();

    auto cond_expr = ps_->value2SymExprOrNew(cond);
    auto cond_comp = std::dynamic_pointer_cast<CompareSymExpr>(cond_expr);
    if (!cond_comp)
        return;
    auto true_expr = ps_->value2SymExprOrNew(true_val);
    auto false_expr = ps_->value2SymExprOrNew(false_val);

    // 创建条件表达式
    auto true_cond = createCompare(cond_comp, true);
    auto false_cond = createCompare(cond_comp, false);
    // 检查条件是否可行
    if (exprEngine_.getSolver().checkFeasible(true_cond)) {
        ps_->envBind(select_inst, true_expr);
        LOG_DEBUG("[handleSelectInst] Select true branch: {}",
                  select_inst->getName().str());
    } else if (exprEngine_.getSolver().checkFeasible(false_cond)) {
        ps_->envBind(select_inst, false_expr);
        LOG_DEBUG("[handleSelectInst] Select false branch: {}",
                  select_inst->getName().str());
    } else {
        LOG_WARN("[handleSelectInst] Select condition is not feasible: {}",
                 cond_expr->toString());
        // 如果条件不可行，绑定一个未定义的值
        ps_->envBind(select_inst, createLoc(nullptr));
    }
}

void TransferVisitor::visitTruncInst(llvm::TruncInst& i) {
    auto* trunc_inst = &i;
    Value* operand = trunc_inst->getOperand(0);
    auto operand_expr = ps_->value2SymExprOrNew(operand);
    ps_->envBind(trunc_inst, operand_expr);
}