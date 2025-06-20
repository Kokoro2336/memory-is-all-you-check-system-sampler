#include "WorkList.h"
#include <llvm/ADT/SmallVector.h>
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/Value.h>
#include <memory>
#include "Analyzer.h"
#include "InstructionStateManager.h"
#include "LibFunc.h"
#include "Log.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "config.h"
#include "utils.h"

namespace {
void handlePHINodes(ProgramState::ProgramStatePtr& state,
                    llvm::BasicBlock* pred, llvm::BasicBlock* succ) {
    // 处理PHI节点
    for (auto& i : *succ) {
        auto* phi = llvm::dyn_cast<llvm::PHINode>(&i);
        if (!phi)
            // PHI一般在基本块的开头
            break;
        llvm::Value* incoming_value = phi->getIncomingValueForBlock(pred);
        auto incoming_value_sym = state->value2SymExpr(incoming_value);
        LOG_INFO("Handle PHI Node : {} in block {} get value {}",
                 getInstructionWithDebugInfo(phi), succ->getName().str(),
                 incoming_value_sym->toString());
        state->envBind(phi, incoming_value_sym);
    }
}
}  // namespace

/**
 * @brief WorkList的主循环，暂时先从main函数开始进行bfs
 */
std::unique_ptr<llvm::Module> WorkList::run(const std::string& start_name) {
    // TODO(qiuy) : 这里应该构建CFG，然后根据拓扑图一个个处理函数并生成函数摘要
    // 暂时先处理main函数

    auto* main_func = M_->getFunction(start_name);
    if (!main_func) {
        CLOG_ERROR("function {} not found", start_name);
        return std::move(M_);
    }

    auto* entry_block = &main_func->getEntryBlock();
    auto dl = main_func->getParent()->getDataLayout();
    auto entry_state = globalInitState_;
    workList_.emplace(entry_state, WorkItem::CallStack_t{}, entry_block,
                      main_func);
    // 初始化函数调用(使用形式参数)
    CLOG_INFO("Work On Function : {}", main_func->getName().str());
    // 暂时只能处理一个基本块，不添加其他的工作项
    while (!workList_.empty()) {
        auto& item = workList_.front();
        auto* l = getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        if (l && l->getHeader() == item.getBB())
            processLoopHeader(item, l);
        else
            processWorkItem(item);
        workList_.pop();
    }
    return std::move(M_);
}

void WorkList::processWorkItem(WorkItem& item) {
    auto* bb = item.getBB();

    // 处理当前基本块的每一条指令
    for (auto it = item.getNextIt(); it != bb->end(); ++it) {
        auto& i = *it;
        LOG_DEBUG("Process Instruction : {}", getInstructionWithDebugInfo(&i));
        if (auto* br = llvm::dyn_cast<llvm::BranchInst>(&i)) {
            handleBranch(br, item);
            return;
        }
        if (auto* ret = llvm::dyn_cast<llvm::ReturnInst>(&i)) {
            handleReturn(ret, item);
            return;
        }
        if (auto* ci = llvm::dyn_cast<llvm::CallInst>(&i)) {
            // 如果转移到了其他地方，直接返回
            if (handleCall(ci, item))
                return;
            continue;
        }
        if (auto* sw = llvm::dyn_cast<llvm::SwitchInst>(&i)) {
            handleSwitch(sw, item);
            return;
        }

        item.state->transfer(i);
    }
}

void WorkList::handleBranch(llvm::BranchInst* br, WorkItem& item) {

    if (br->isConditional()) {
        auto* true_block = br->getSuccessor(0);
        auto* false_block = br->getSuccessor(1);
        auto cond = item.state->value2SymExpr(br->getCondition());

        if (cond->getKind() == SymExpr::Kind::Compare) {
            auto compare_expr = std::dynamic_pointer_cast<CompareSymExpr>(cond);
            auto true_sym = SymExprFactory::createCompare(compare_expr, true);
            auto false_sym = SymExprFactory::createCompare(compare_expr, false);
            auto true_state = std::make_shared<ProgramState>(*item.state);
            auto false_state = std::make_shared<ProgramState>(*item.state);
            true_state->addPathConstraint(true_sym);
            false_state->addPathConstraint(false_sym);
            if (true_state->isFeasible()) {
                handlePHINodes(true_state, item.getBB(), true_block);
                workList_.emplace(
                    true_state, item.callStack, true_block, item.getCurrFunc(),
                    getVisitCountWhenLeavingBasicBlock(item, true_block));
            }
            if (false_state->isFeasible()) {
                // 如果分支离开循环，重置计数器
                handlePHINodes(false_state, item.getBB(), false_block);
                workList_.emplace(
                    false_state, item.callStack, false_block,
                    item.getCurrFunc(),
                    getVisitCountWhenLeavingBasicBlock(item, false_block));
            }
        }
    } else {
        // 无条件分支
        auto* target_block = br->getSuccessor(0);
        handlePHINodes(item.state, item.getBB(), target_block);
        // 检查无条件分支是否离开循环
        workList_.emplace(
            item.state, item.callStack, target_block, item.getCurrFunc(),
            getVisitCountWhenLeavingBasicBlock(item, target_block));
    }
}

inline bool WorkList::exceedsLoopLimit(WorkItem& item) {
    if (++item.getLoopHeaderVisitCount() >
        CONFIG.program_config.max_loop_times) {
        item.getLoopHeaderVisitCount() = 0;
        return true;
    }
    return false;
}

void WorkList::processLoopHeader(WorkItem& item, llvm::Loop* l) {
    if (!exceedsLoopLimit(item)) {
        // 如果没有超出循环限制，正常处理
        processWorkItem(item);
    } else {
        // TODO(qiuy) : 添加widen等处理循环的方法
        // 这里直接把跳出循环循环的后继块添加到工作列表中
        LOG_DEBUG("Exceeds loop limit, skipping loop header ");
        // 获取所有循环出口块
        llvm::SmallVector<llvm::BasicBlock*, 4> exits;
        l->getExitBlocks(exits);
        for (auto* exit_bb : exits) {
            workList_.emplace(item.state, item.callStack, exit_bb,
                              item.getCurrFunc(), /*reset*/ 0);
        }
    }
}

bool WorkList::handleCall(llvm::CallInst* call, WorkItem& item) {
    // TODO(qiuy) : 使用函数摘要机制而不是单纯内联
    auto* callee = call->getCalledFunction();

    if (!callee) {
        // 处理间接调用
        LOG_INFO("Indirect call to {}",
                 call->getCalledOperand()->getName().str());
        return false;  // 直接返回，暂时不处理间接调用
    }
    if (callee->isDeclaration()) {
        // 处理声明/库函数调用
        LOG_INFO("Call to library function : {}", callee->getName().str());
        // 记录一次执行(这个指令可能出现内存问题)
        RecordEXE(call);
        // 使用函数模型处理库函数调用
        auto& model_manager = FunctionModelManager::getInstance();
        if (!model_manager.handleCall(call, item.state)) {
            LOG_WARN("Handle unknown library function call : {}",
                     callee->getName().str());
        }
        return false;  // 继续处理当前基本块
    }
    CLOG_INFO("Process inline call : {}", callee->getName().str());
    // 处理用户函数调用
    // 1) 克隆当前状态
    auto callee_state = std::make_shared<ProgramState>(*item.state);
    // 2) 绑定参数
    unsigned idx = 0;
    for (auto& formal : callee->args()) {
        auto* actual = call->getArgOperand(idx++);
        callee_state->envBind(&formal, callee_state->value2SymExpr(actual));
    }

    CallFrame frame;
    frame.callInst = call;
    frame.callState =
        WorkItemState(item.getBB(), std::next(call->getIterator()),
                      item.getCurrFunc(), item.getLoopHeaderVisitCount());
    auto cs = item.callStack;
    cs.push_back(frame);
    // 3) 内联分析
    auto* entry = &callee->getEntryBlock();
    workList_.emplace(callee_state, cs, entry, callee, 0);
    // 会转移到其他地方，返回true，提醒调用者结束当前基本块的分析
    return true;
}
void WorkList::handleReturn(llvm::ReturnInst* ret, WorkItem& item) {
    if (item.callStack.empty()) {
        return;
    }
    // 1) 弹出调用帧
    auto frame = item.callStack.back();
    CLOG_INFO("Process return : {} ",
              frame.callInst->getCalledFunction()->getName().str());
    item.callStack.pop_back();
    // 2) 获取返回值
    if (ret->getReturnValue()) {
        auto ret_val = item.state->value2SymExpr(ret->getReturnValue());
        // 3) 绑定返回值
        item.state->envBind(frame.callInst, ret_val);
    }
    // 4) 恢复状态
    workList_.emplace(item.state, item.callStack, frame.callState);
}

void WorkList::handleSwitch(llvm::SwitchInst* sw, WorkItem& item) {
    auto* condition = sw->getCondition();
    auto cond_expr = item.state->value2SymExpr(condition);
    // 为 default 分支创建一个状态，并预先添加所有 case 的不等约束
    auto default_state = std::make_shared<ProgramState>(*item.state);

    // 遍历所有 case
    for (const auto& case_handle : sw->cases()) {
        auto* case_val_const = case_handle.getCaseValue();
        auto case_val_expr = createConst(case_val_const->getZExtValue());

        // 1. 处理 case 分支 (cond == case_val)
        auto case_state = std::make_shared<ProgramState>(*item.state);
        auto case_cond = SymExprFactory::createCompare(cond_expr, case_val_expr,
                                                       CompareSymExpr::Op::Eq);
        case_state->addPathConstraint(case_cond);

        if (case_state->isFeasible()) {
            auto* case_bb = case_handle.getCaseSuccessor();
            handlePHINodes(case_state, item.getBB(), case_bb);
            workList_.emplace(
                case_state, item.callStack, case_bb, item.getCurrFunc(),
                getVisitCountWhenLeavingBasicBlock(item, case_bb));
            if (!case_cond->isUnknown()) {
                // 如果 case 在编译期确定，不需要再添加其他分支
                return;
            }
        }
        // 2. 为 default 分支添加不等约束 (cond != case_val)
        auto default_path_cond = SymExprFactory::createCompare(
            cond_expr, case_val_expr, CompareSymExpr::Op::Ne);
        default_state->addPathConstraint(default_path_cond);
    }

    // 3. 处理 default 分支
    if (default_state->isFeasible()) {
        auto* default_bb = sw->getDefaultDest();
        handlePHINodes(default_state, item.getBB(), default_bb);
        workList_.emplace(default_state, item.callStack, default_bb,
                          item.getCurrFunc(),
                          getVisitCountWhenLeavingBasicBlock(item, default_bb));
    }
}
