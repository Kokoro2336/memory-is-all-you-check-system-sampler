#include "WorkList.h"
#include <llvm/ADT/SmallVector.h>
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/Value.h>
#include <llvm/Support/Casting.h>
#include <cstdint>
#include <memory>
#include "Analyzer.h"
#include "Log.h"
#include "MemoryRegionFactory.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "utils.h"

namespace {}  // namespace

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
        auto item = std::move(workList_.top());
        workList_.pop();
        auto* l = getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        if (l && l->getHeader() == item.getBB())
            processLoopHeader(item, l);
        else
            processWorkItem(item);
    }
    return std::move(M_);
}

void WorkList::processWorkItem(WorkItem& item) {
    // 同步solver
    solver_.synTo(item.state->getConstraintHead());

    auto* bb = item.getBB();
    ProgramState::ProgramStatePtr state = item.getState();
    for (auto it = item.getNextIt(); it != bb->end(); ++it) {
        auto& i = *it;
        LOG_DEBUG("Process instruction : {} ", getInstructionWithDebugInfo(&i));
        if (transferVisitor_.visitInst(i, &item)) {
            // 返回true表示需要退出当前基本块的处理(内联call , Branch , ret等等)
            LOG_DEBUG("Exit current work item after instruction : {}",
                      getInstructionWithDebugInfo(&i));
            return;
        }
    }
}

void WorkList::processLoopHeader(WorkItem& item, llvm::Loop* l) {
    if (!item.exceedsLoopLimit()) {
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
            addWork(item.state, item.callStack, exit_bb, item.getCurrFunc(), 0);
        }
    }
}

void WorkList::initializeGlobals() {
    globalInitState_ = std::make_shared<ProgramState>(DL);
    for (auto& gv : M_->globals()) {
        if (gv.hasInitializer()) {
            //TODO(qiuy):支持更多种类的初始化
            // 获取全局变量大小
            uint64_t size = DL.getTypeAllocSize(gv.getValueType());
            auto size_expr = createConst(size);
            // 创建全局变量区域
            auto region = MemoryRegionFactory::createGlobal(&gv, size_expr);
            // 为变量设置初始值
            auto* initializer = gv.getInitializer();
            LOG_INFO("Initialize global variable: {} ,size = {}",
                     gv.getName().str(), size);
            SymExprPtr init_expr = nullptr;
            if (initializer->isZeroValue()) {
                // 零初始化
                init_expr = createConst(0);
            } else if (auto* ci =
                           llvm::dyn_cast<llvm::ConstantInt>(initializer)) {
                // 整数常量初始化
                init_expr = createConst(ci->getZExtValue());
            } else if (auto* f = llvm::dyn_cast<llvm::Function>(initializer)) {
                auto func_region = MemoryRegionFactory::createFunction(
                    f, createConst(DL.getPointerSize()));
                init_expr = SymExprFactory::createLoc(func_region);
            } else {
                // 其他类型初始化 - 可以根据需要扩展
                auto symbol_name = "global_" + gv.getName().str();
                init_expr = SymExprFactory::createVar(symbol_name);
            }
            // 绑定到环境
            globalInitState_->storeBind(region, init_expr);
            globalInitState_->envBind(&gv, SymExprFactory::createLoc(region));
        }
    }
}