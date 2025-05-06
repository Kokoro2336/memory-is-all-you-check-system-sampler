#include "WorkList.h"
#include <llvm/IR/BasicBlock.h>
#include <memory>
#include "Log.h"
#include "ProgramState.h"
#include "SymExpr.h"

void WorkList::run() {
    auto* entry_block = &F_->getEntryBlock();
    auto dl = F_->getParent()->getDataLayout();
    auto entry_state = std::make_shared<ProgramState>(dl);
    addState(entry_block, entry_state);

    LOG_INFO << ("Work On Function : " + F_->getName().str());
    // 暂时只能处理一个基本块，不添加其他的工作项
    while (!workList_.empty()) {
        auto& item = workList_.front();
        auto* l = Li_.getLoopFor(item.BB);
        if (l && l->getHeader() == item.BB)
            processLoopHeader(item);
        else
            processWorkItem(item);
        workList_.pop();
    }
}

void WorkList::addState(llvm::BasicBlock* BB,
                        ProgramState::ProgramStatePtr state) {
    workList_.emplace(WorkItem{BB, std::move(state)});
}

void WorkList::processWorkItem(WorkItem& item) {
    auto* bb = item.BB;

    // 处理当前基本块的每一条指令
    for (auto& i : *bb) {
        // LOG_INFO << ("Process Instruction : " + getInstructionWithDebugInfo(&i))
        //          << "state ptr : " << item.state.get();
        if (auto* br = llvm::dyn_cast<llvm::BranchInst>(&i)) {
            handleBranch(br, item);
        } else {
            item.state->transfer(i);
        }
    }
}

void WorkList::handleBranch(llvm::BranchInst* br, WorkItem& item) {
    // 处理条件分支
    if (br->isConditional()) {
        auto* true_block = br->getSuccessor(0);
        auto* false_block = br->getSuccessor(1);
        auto cond = item.state->value2SymExpr(br->getCondition());
        auto test = std::dynamic_pointer_cast<CompareSymExpr>(cond);
        if (cond->getKind() == SymExpr::Kind::Compare) {
            auto compare_expr = std::dynamic_pointer_cast<CompareSymExpr>(cond);
            auto true_sym = item.state->createCompare(compare_expr, true);
            auto false_sym = item.state->createCompare(compare_expr, false);
            auto true_state = std::make_shared<ProgramState>(*item.state);
            auto false_state = std::make_shared<ProgramState>(*item.state);
            true_state->addPathConstraint(true_sym);
            false_state->addPathConstraint(false_sym);
            if (true_state->isFeasible()) {
                addState(true_block, true_state);
            }
            if (false_state->isFeasible()) {
                addState(false_block, false_state);
            }
        }
    } else {
        auto* target_block = br->getSuccessor(0);
        addState(target_block, item.state);
    }
}

bool WorkList::exceedsLoopLimit(llvm::BasicBlock* BB) {
    auto it = loopHeaderVisitCount_.find(BB);
    if (it != loopHeaderVisitCount_.end()) {
        it->second++;
        if (it->second > 10) {
            it->second = 0;
            return true;
        }
    } else {
        loopHeaderVisitCount_[BB] = 1;
    }
    return false;
}

void WorkList::processLoopHeader(WorkItem& item) {
    if (!exceedsLoopLimit(item.BB)) {
        // 如果没有超出循环限制，正常处理
        processWorkItem(item);
    } else {
        // 如果超出循环限制，直接跳过
        LOG_INFO << "Exceeds loop limit, skipping loop header ";
    }
}