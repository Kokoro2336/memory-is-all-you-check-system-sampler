#include "WorkList.h"
#include <llvm/ADT/SmallVector.h>
#include <llvm/Analysis/CallGraph.h>
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/Value.h>
#include <llvm/Support/Casting.h>
#include <cstdint>
#include <memory>
#include <mutex>
#include "Analyzer.h"
#include "Log.h"
#include "MemoryRegionFactory.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "SymExprFactory.h"
#include "utils.h"
namespace {}  // namespace

std::unique_ptr<llvm::Module> WorkList::run(const std::string& start_name) {
    // 初始化全局变量
    initializeGlobals();

    if (start_name.empty()) {
        // 没有指定入口函数，分析所有入度为0的函数
        LOG_INFO(
            "No entry function specified, analyzing all entry-point functions");
        analyzeEntryPointFunctions();
    } else {
        // 指定了入口函数，只从该函数开始分析
        LOG_INFO("Analyzing from specified entry function: {}", start_name);
        analyzeFromEntryFunction(start_name);
    }

    return std::move(M_);
}

void WorkList::analyzeEntryPointFunctions() {
    // 找到所有入度为0的函数（入口点函数）
    auto entry_functions = findEntryPointFunctions();

    if (entry_functions.empty()) {
        LOG_WARN("No entry-point functions found in the module");
        return;
    }

    LOG_INFO("Found {} entry-point functions to analyze",
             entry_functions.size());
    for (auto* func : entry_functions) {
        LOG_DEBUG("Entry-point function: {}", func->getName().str());
    }

    // 分析每个入口点函数
    for (llvm::Function* func : entry_functions) {
        LOG_INFO("Starting analysis from entry-point function: {}",
                 func->getName().str());
        analyzeFunction(func);
    }
}

std::vector<llvm::Function*> WorkList::findEntryPointFunctions() {
    // 构建调用图
    llvm::CallGraph cg(*M_);

    // 统计每个函数的入度
    std::unordered_map<llvm::Function*, int> in_degree;
    std::vector<llvm::Function*> all_functions;

    // 初始化所有有定义的函数
    for (auto& f : *M_) {
        if (!f.isDeclaration()) {
            all_functions.push_back(&f);
            in_degree[&f] = 0;
        }
    }

    // 计算入度
    for (auto* f : all_functions) {
        auto* cg_node = cg[f];
        for (auto& call_record : *cg_node) {
            if (auto* callee = call_record.second->getFunction()) {
                if (!callee->isDeclaration()) {
                    in_degree[callee]++;
                }
            }
        }
    }

    // 收集入度为0的函数
    std::vector<llvm::Function*> entry_functions;
    for (auto* f : all_functions) {
        if (in_degree[f] == 0) {
            entry_functions.push_back(f);
        }
    }

    return entry_functions;
}

void WorkList::analyzeFromEntryFunction(const std::string& start_name) {
    auto* main_func = M_->getFunction(start_name);
    if (!main_func) {
        CLOG_ERROR("Entry function {} not found", start_name);
        return;
    }

    if (main_func->isDeclaration()) {
        CLOG_ERROR("Entry function {} is only a declaration", start_name);
        return;
    }

    analyzeFunction(main_func);
}

void WorkList::analyzeFunction(llvm::Function* func) {
    if (func->isDeclaration()) {
        LOG_DEBUG("Skipping declaration: {}", func->getName().str());
        return;
    }

    LOG_INFO("Analyzing function: {}", func->getName().str());

    // 创建函数的初始状态（基于全局状态的副本）
    auto entry_state = std::make_shared<ProgramState>(*globalInitState_);

    // 初始化函数参数为未知符号
    initializeFunctionParameters(func, entry_state);

    // 获取函数入口基本块
    auto* entry_block = &func->getEntryBlock();

    // 将入口点添加到工作列表
    workList_.emplace(entry_state, WorkItem::CallStack_t{}, entry_block, func);

    // 处理工作列表中的所有项目（包括函数调用产生的新工作项）
    while (!workList_.empty()) {
        auto item = std::move(workList_.top());
        workList_.pop();

        auto* l = getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        if (l && l->getHeader() == item.getBB()) {
            processLoopHeader(item, l);
        } else {
            processWorkItem(item);
        }
    }

    LOG_DEBUG("Completed analysis starting from function: {}",
              func->getName().str());
}

void WorkList::initializeFunctionParameters(
    llvm::Function* func, const ProgramState::ProgramStatePtr& state) const {
    for (auto& arg : func->args()) {
        // 为每个参数创建未知符号
        SymExprPtr init_expr = nullptr;
        auto* arg_type = arg.getType();
        if (auto* _ = llvm::dyn_cast<llvm::IntegerType>(arg_type)) {
            // 整数类型参数 - 创建未知符号变量
            auto symbol_name =
                "param_" + func->getName().str() + "_" + arg.getName().str();
            init_expr = SymExprFactory::createVar(symbol_name);

            LOG_DEBUG("Initialize integer parameter: {} as symbol {}",
                      arg.getName().str(), symbol_name);
        } else if (llvm::isa<llvm::PointerType>(arg_type)) {

            // 绑定一个未知指针和一个最小的区域
            auto region =
                MemoryRegionFactory::createSymbolic(nullptr, createConst(1));
            init_expr =
                SymExprFactory::createLoc(region, LocSymExpr::State::UNKNOWN);
            LOG_DEBUG("Initialize pointer parameter: {} as unknown pointer",
                      arg.getName().str());

        } else if (arg_type->isStructTy() || arg_type->isArrayTy()) {
            // 结构体或数组类型参数 - 创建一个符号区域
            uint64_t size = DL.getTypeAllocSize(arg_type);
            auto size_expr = createConst(size);
            auto region =
                MemoryRegionFactory::createSymbolic(nullptr, size_expr);
            // 创建一个指针
            init_expr = SymExprFactory::createLoc(region);
        } else {
            // 其他类型参数 - 可以根据需要扩展
            init_expr = SymExprFactory::createVar(
                "param_" + func->getName().str() + "_" + arg.getName().str());
        }
        // 直接绑定符号值
        state->envBind(&arg, init_expr);
        LOG_DEBUG("Initialized parameter: {} of function {}",
                  arg.getName().str(), func->getName().str());
    }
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
        processWorkItem(item);
    } else {
        LOG_DEBUG("Exceeds loop limit, skipping loop header ");

        // 获取因循环条件失败而退出的块
        auto* natural_exit = getNaturalLoopExit(l);
        if (natural_exit) {
            LOG_DEBUG("Found natural loop exit: {}",
                      getInstructionWithDebugInfo(&natural_exit->front()));
            addWork(item.state, item.callStack, natural_exit,
                    item.getCurrFunc(), 0);
        } else {
            LOG_WARN(
                "Could not find natural loop exit, falling back to all exits");
            llvm::SmallVector<llvm::BasicBlock*, 4> exits;
            l->getExitBlocks(exits);
            for (auto* exit_bb : exits) {
                addWork(item.state, item.callStack, exit_bb, item.getCurrFunc(),
                        0);
            }
        }
    }
}

// 新增函数：获取自然循环出口
llvm::BasicBlock* WorkList::getNaturalLoopExit(llvm::Loop* loop) {
    auto* header = loop->getHeader();
    auto* terminator = header->getTerminator();

    // 检查循环头是否是条件分支
    if (auto* br = llvm::dyn_cast<llvm::BranchInst>(terminator)) {
        if (br->isConditional()) {
            // 获取两个后继块
            auto* true_succ = br->getSuccessor(0);
            auto* false_succ = br->getSuccessor(1);

            // 检查哪个后继块在循环外（这就是自然出口）
            if (!loop->contains(true_succ)) {
                return true_succ;
            }
            if (!loop->contains(false_succ)) {
                return false_succ;
            }
        }
    }

    return nullptr;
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
            } else if (auto* _ = llvm::dyn_cast<llvm::ConstantPointerNull>(
                           initializer)) {
                // 空指针初始化
                init_expr = SymExprFactory::createLoc(nullptr);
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