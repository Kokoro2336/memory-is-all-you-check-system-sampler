#include "ExprEngine.h"
#include <llvm/ADT/SmallVector.h>
#include <llvm/Analysis/CallGraph.h>
#include <llvm/IR/BasicBlock.h>
#include <llvm/IR/DebugInfoMetadata.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/Value.h>
#include <llvm/Support/Casting.h>
#include <cstdint>
#include <memory>
#include "AnalysisManger.h"
#include "Analyzer.h"
#include "Log.h"
#include "MemRegionManager.h"
#include "ProgramState.h"
#include "SymExpr.h"
#include "SymExprManager.h"
#include "utils.h"
namespace {

// 统计给定状态的大小
void logStateSize(const ProgramState::ProgramStatePtr& state) {
    auto env_size = state->getEnvMap().size();
    auto store_size = state->getStore().size();
    auto mallocated_size = state->getMallocedRegions().size();
    auto freed_size = state->getFreedRegions().size();
    LOG_DEBUG("Current state size: env={}, store={}, mallocated={}, freed={}",
              env_size, store_size, mallocated_size, freed_size);
}

// 递归解析DIType获取基本具体类型的大小(字节)
uint64_t getBaseTypeSize(llvm::DIType* type) {
    if (!type)
        return 0;
    while (auto* derived_type = llvm::dyn_cast<llvm::DIDerivedType>(type)) {
        type = derived_type->getBaseType();
        if (!type)
            return 0;
    }

    // 现在type时DICompositeType或DIBasicType
    if (auto* composite_type = llvm::dyn_cast<llvm::DICompositeType>(type)) {
        // 复合类型，返回其大小
        return composite_type->getSizeInBits() / 8;  // 转换为字节
    }
    if (auto* basic_type = llvm::dyn_cast<llvm::DIBasicType>(type)) {
        // 基本类型，直接返回大小
        return basic_type->getSizeInBits() / 8;  // 转换为字节
    }
    return 0;
}

}  // namespace

std::unique_ptr<llvm::Module> ExprEngine::run(const std::string& start_name) {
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

void ExprEngine::analyzeEntryPointFunctions() {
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

std::vector<llvm::Function*> ExprEngine::findEntryPointFunctions() {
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

void ExprEngine::analyzeFromEntryFunction(const std::string& start_name) {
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

void ExprEngine::analyzeFunction(llvm::Function* func) {
    if (func->isDeclaration()) {
        LOG_DEBUG("Skipping declaration: {}", func->getName().str());
        return;
    }

    LOG_INFO("Analyzing function: {}", func->getName().str());

    // 创建函数的初始状态（基于全局状态的副本）
    auto entry_state = std::make_shared<ProgramState>(*globalInitState_);

    // 初始化函数参数为未知符号
    entry_state = initializeFunctionParameters(func, entry_state);

    // 获取函数入口基本块
    auto* entry_block = &func->getEntryBlock();

    // 将入口点添加到工作列表
    workList_.emplace(entry_state, WorkItem::CallStack_t{}, entry_block, func);

    // 处理工作列表中的所有项目（包括函数调用产生的新工作项）
    int step = 1000;
    while (!workList_.empty() && --step > 0) {
        auto item = workList_.pop();
        // 统计当前状态的大小
        // logStateSize(item.getState());
        // if constexpr (std::is_same_v<TieredDFSWorkList, decltype(workList_)>) {
        //     LOG_DEBUG("Covered blocks: {}", workList_.getCoveredBlocks());
        // }

        auto* l = getLoopInfo(item.getCurrFunc()).getLoopFor(item.getBB());
        if (l && l->getHeader() == item.getBB()) {
            processLoopHeader(item, l);
        } else {
            processWorkItem(item);
        }
    }

    if (step == 0) {
        LOG_DEBUG("Reached maximum step limit, stopping analysis early");
    };

    LOG_DEBUG("Completed analysis starting from function: {}",
              func->getName().str());
}

ProgramState::ProgramStatePtr ExprEngine::initializeFunctionParameters(
    llvm::Function* func, const ProgramState::ProgramStatePtr& state) const {

    if (func->getName() == "main") {
        // main函数的参数通常是argc和argv
        if (func->arg_size() == 2) {
            auto* argc = func->getArg(0);
            auto* argv = func->getArg(1);
            // argc - 整数类型，直接绑定一个符号值
            auto argc_expr = createVar(func);
            // argc >= 1
            auto constraint =
                createCompare(argc_expr, createConst(2), CompareSymExprOp::Ge);
            auto new_state = state->addConstraint(constraint);

            new_state->envBind(argc, argc_expr);
            auto region = createSymbolicRegion(
                nullptr, createBinary(createBinary(argc_expr, createConst(1),
                                                   BinarySymExprOp::Add),
                                      createConst(8), BinarySymExprOp::Mul));
            auto argv_expr = createLoc(region);
            new_state->envBind(argv, argv_expr);
            LOG_DEBUG(
                "Initialized main function parameters: argc and argv , argc = "
                "{} , region = {} , argv = {}",
                argc_expr->toString(), region->toString(),
                argv_expr->toString());
            return new_state;
        }
        return state;
    }
    // 首先尝试获得调试信息
    llvm::DISubprogram* sp = func->getSubprogram();
    llvm::DISubroutineType* func_type =
        sp ? llvm::dyn_cast<llvm::DISubroutineType>(sp->getType()) : nullptr;
    llvm::DITypeRefArray param_types =
        func_type ? func_type->getTypeArray() : llvm::DITypeRefArray();

    for (auto& arg : func->args()) {
        // 为每个参数创建未知符号
        SymExprPtr init_expr = nullptr;
        auto* arg_type = arg.getType();
        if (llvm::isa<llvm::PointerType>(arg_type)) {
            uint64_t pointed_size = 1;
            // 尝试通过调试信息获取指针指向类型的大小
            if (param_types.size() > arg.getArgNo() + 1) {
                llvm::DIType* arg_di_type = param_types[arg.getArgNo() + 1];
                if (auto* derived_type =
                        llvm::dyn_cast<llvm::DIDerivedType>(arg_di_type)) {
                    auto* base_type = derived_type->getBaseType();
                    pointed_size = getBaseTypeSize(base_type);
                } else {
                    pointed_size = getBaseTypeSize(arg_di_type);
                }
            }
            LOG_INFO(
                "Function {} parameter {} is a pointer, "
                "using pointed type size = {}",
                func->getName().str(), arg.getName().str(), pointed_size);
            // 绑定一个未知指针和一个最小的区域
            auto region =
                createSymbolicRegion(nullptr, createConst(pointed_size));
            init_expr = createLoc(region, LocSymExpr::State::UNKNOWN);
            LOG_DEBUG("Initialize pointer parameter: {} as unknown pointer",
                      arg.getName().str());

        } else {
            // 其他类型参数 - 可以根据需要扩展
            init_expr = createVar(func);
        }
        // 直接绑定符号值
        state->envBind(&arg, init_expr);
        LOG_DEBUG("Initialized parameter: {} of function {}",
                  arg.getName().str(), func->getName().str());
    }
    return state;
}

void ExprEngine::processWorkItem(WorkItem& item) {
    // 同步solver
    solver_.synTo(item.state->getConstraintHead());

    auto* bb = item.getBB();
    ProgramState::ProgramStatePtr state = item.getState();
    for (auto it = item.getNextIt(); it != bb->end(); ++it) {
        auto& i = *it;
        currentInstructionDebugInfo_ = getInstructionWithDebugInfo(&i);
        LOG_DEBUG("Process instruction : {} ", currentInstructionDebugInfo_);
        if (transferVisitor_.visitInst(i, &item)) {
            // 返回true表示需要退出当前基本块的处理(内联call , Branch , ret等等)
            LOG_DEBUG("Exit current work item after instruction : {}",
                      currentInstructionDebugInfo_);
            return;
        }
    }
}

void ExprEngine::processLoopHeader(WorkItem& item, llvm::Loop* l) {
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

void ExprEngine::initializeGlobals() {
    globalInitState_ = std::make_shared<ProgramState>(DL);
    for (auto& gv : M_->globals()) {
        if (gv.hasInitializer()) {
            //TODO(qiuy):支持更多种类的初始化
            // 获取全局变量大小
            uint64_t size = DL.getTypeAllocSize(gv.getValueType());
            auto size_expr = createConst(size);
            // 创建全局变量区域
            auto region = createGlobalRegion(&gv, size_expr);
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
                auto func_region =
                    createFunctionRegion(f, createConst(DL.getPointerSize()));
                init_expr = createLoc(func_region);
            } else if (llvm::dyn_cast<llvm::ConstantPointerNull>(initializer)) {
                // 空指针初始化
                init_expr = createLoc(nullptr);
            } else {
                // 其他类型初始化 - 可以根据需要扩展
                init_expr = createVar(nullptr);
            }
            // 绑定到环境
            globalInitState_->storeBind(region, init_expr);
            globalInitState_->envBind(&gv, createLoc(region));
        }
    }
}