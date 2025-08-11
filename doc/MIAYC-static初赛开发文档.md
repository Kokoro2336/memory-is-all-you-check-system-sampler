# MIAYC Static Analyzer初赛开发文档

## 1. 总体介绍

MIAYC Static Analyzer是MIAYC项目的静态分析部分，为整个项目提供了以下功能：
1. **充当项目的前端**。接收用户输入的代码和配置，进行符号执行静态分析，输出初步分析报告，并将经过特殊标记的IR传递给动态分析部分。
2. **提供符号执行静态分析**。使用LLVM IR进行符号执行静态分析，能够对代码进行深度分析，识别潜在的内存问题。
3. **提供与动态分析部分的接口**。将分析结果传递给动态分析部分，供其进行进一步的内存检测。
4. **提供用户友好的配置选项**。允许用户自定义分析规则和范围，满足不同场景的需求。
5. **提供完整的日志和报告功能**。生成详细的分析日志和报告，帮助用户理解代码中的潜在问题。

项目的主要目标是实现高性能、高准确度的静态分析，并与动态分析部分无缝集成。其整体架构如下图所示：

![静态架构](/image/静态架构.png)

本文档将分别介绍图示五个模块的设计思路，并提供相关的代码实现和使用示例。

## 2. 工作流程

大体工作流程如下：

![工作流程](/image/static_flowchart/WorkList流程图.png)

核心算法为使用WorkList管理WorkItem，并使用BFS/DFS算法不断迭代分析每个WorkItem，再交由**每一层的具体代码**进行状态转移。当WorkItem被分析完后，进行错误分析(Analysis)，通过分析指令中的错误范式，为每个指令与函数生成特定的分析报告，并且在Metadata中插入标记位用于指导下游动态分析的插桩。


## 3. 目录结构

```bash
> tree -L 2
.
├── bin 
├── CMakeLists.txt # CMake配置文件
├── include # 项目头文件目录
│   ├── Analyzer.h # 结果分析器类
│   ├── BindMap.h # 符号绑定映射类
│   ├── Checker.h # 检查器类
│   ├── CheckResult.h # 检查结果类
│   ├── InstructionState.h # 指令状态类
│   ├── InstructionStateManager.h # 指令状态管理类
│   ├── LibFunc.h # 库函数类
│   ├── MemoryRegionFactory.h # 内存区域工厂类
│   ├── MemoryRegion.h # 内存区域类
│   ├── ProgramState.h # 程序状态类
│   ├── Solver.h # 求解器类
│   ├── SymbolCache.h # 符号缓存类
│   ├── SymExprFactory.h # 符号表达式工厂类
│   ├── SymExpr.h # 符号表达式类
│   ├── TransferVisitor.h # 转移访问者类
│   ├── WorkItem.h # 工作项类
│   └── WorkList.h # 工作列表类
├── irtest # 测试用的IR文件夹
│   ├── compile.sh
│   ├── DoubleFree.c
│   ├── HeapOverFlow.c
│   ├── MemoryLeak.c
│   ├── UseAfterFree.c
├── main.cpp  # 主程序入口
├── README.md
├── src # 源代码目录
│   ├── Analyzer.cpp
│   ├── Checker.cpp
│   ├── config.cpp
│   ├── LibFunc.cpp
│   ├── MemoryRegion.cpp
│   ├── ProgramState.cpp
│   ├── Solver.cpp
│   ├── SymbolCache.cpp
│   ├── SymExpr.cpp
│   ├── SymExprFactory.cpp
│   ├── TransferVisitor.cpp
│   ├── utils.cpp
│   └── WorkList.cpp
├── test # 测试目录
│   └── juliet-test
└── utils # 工具目录
    ├── config.h
    ├── Def.h
    ├── Log.h
    └── utils.h
```


## 4. IR Module Reader Layer

![](/image/static_flowchart/ReaderLayer流程图.png)

这一层是静态分析的前端，用于读入用户输入的IR与命令IR行或配置文件。我们将IR Module组织成Basic Block的CFG(Control Flow Graph)后续的所有分析均基于CFG进行。同时分析得到模块中的CG(Call Graph)用于分析函数调用，分析Dominator Tree以及LoopInfo得到Basic Block的支配关系和循环关系用于针对循环和常见的程序范式执行进一步的优化与分析。

主要代码位于`static/utils/config.h`与`static/include/WorkList.h`中。以下为主要代码片段：

### 4.1 config.h
```cpp
struct MetadataRuleConfig {
    double error_dangerous_threshold_ratio = 0.2;
    int error_dubious_first_n_times = 3;
    double warning_dangerous_threshold_ratio = 0.7;
    double warning_dubious_first_n_min_ratio = 0.2;
    int warning_dubious_first_n_times = 2;
};

struct ProgramConfig {
    bool treat_warnings_as_errors = false;
    int max_loop_times = 11;
    int max_function_depth = 5;
    std::string log_path = "logs/app.log";
};

// 全局单例
class Config {
   public:
    static Config& getInstance() {
        static Config instance;
        return instance;
    }
    Config(const Config&) = delete;
    Config& operator=(const Config&) = delete;
    Config(Config&&) = delete;
    Config& operator=(Config&&) = delete;

    MetadataRuleConfig metadata_rule_config;
    ProgramConfig program_config;

    void parse(const std::string& config_file_path = "");

   private:
    Config() {}  // C++ defaults are applied here through member initialization

    void apply_preset(const std::string& preset_name);
};

#define CONFIG Config::getInstance()
```
我们提供了`MetadataRuleConfig`和`ProgramConfig`两个结构体来存储元数据规则配置和程序配置。用户可以通过修改这些配置来定制静态分析的行为。以及`Config`单例类来管理这些配置。用户可以通过调用`Config::getInstance()`来获取配置实例，并通过`parse`方法读取配置文件。


### 4.2 WorkList.h

```cpp
class WorkList {
    ...
    std::map<llvm::Function*, llvm::LoopInfo> loopInfoCache_;
    std::map<llvm::Function*, llvm::DominatorTree> dominatorTreeCache_;
    llvm::LoopInfo& getLoopInfo(llvm::Function* F) {
        auto it = loopInfoCache_.find(F);
        if (it != loopInfoCache_.end()) {
            return it->second;
        }
        auto& dt = getDominatorTree(F);
        auto& li = loopInfoCache_[F];
        li.analyze(dt);
        return li;
    }
    llvm::DominatorTree& getDominatorTree(llvm::Function* F) {
        auto it = dominatorTreeCache_.find(F);
        if (it != dominatorTreeCache_.end()) {
            return it->second;
        }
        auto& dt = dominatorTreeCache_[F];
        dt.recalculate(*F);
        return dt;
    }
    ...
}
```
`WorkList.h`中提供了基本的API接口，包括获取循环信息和支配树信息的接口。这些接口可以帮助我们在静态分析过程中快速获取所需的程序结构信息，从而提高分析效率和精度。

<!-- TODO(qiuy) 这一部分需要等基本开发完后进一步补充 -->

## 5. Program State Analysis Layer

这一层是静态分析的核心模块几乎所有工作都在这一层进行，我们使用`WorkList`,`WorkItem`,`ProgramState`三个核心类来组织和管理程序状态分析,由`TransferVisitor`和可扩展的`FunctionModelManager`(隶属于Function Summary Layer)来进行状态转移，由`Checker`来进行内存问题的分析，我们将会详细讨论这部分的设计思路和实现细节。

在介绍这两个核心类之前，我们先介绍一下本项目符号执行的基础类：`SymExpr`与`MemoryRegion`。这两个类分别是对程序中抽象符号值的建模和内存的建模。
`SymExpr`类用于表示程序中的符号值，它可以是一个变量、常量或指针。`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体甚至是一段函数代码段。

### 5.1 SymExpr

![SymExpr](/image/static_doc_graphs/SymExpr类图.png)
`SymExpr`类的设计理念参考CSA中的`SVal`类，旨在提供一种灵活多变的运行时多态来表示程序中复杂多变的符号值。
我们提供了以下几种类型：
- `SymExpr`：表示一个符号值的抽象基类，所有符号值类型都继承自这个类。提供了基本的多态类型接口，和一些通用的虚函数如`getKind`，`KindToString`，`toString`等。
- `SymExprBase`：一个CRTP模板基类，继承自`SymExpr`。它为派生类自动实现`getKind`和`KindToString`方法，减少了样板代码。
- `ConstSymExpr`：继承自`SymExprBase`，表示一个常量符号值。它包含一个`ConstType`类型的值。
- `VarSymExpr`：继承自`SymExprBase`，表示一个变量符号值。它包含一个变量名。
- `BinOpSymExpr`：一个为二元和比较表达式设计的通用CRTP基类，继承自`SymExprBase`。它持有操作符和左右两个`SymExprPtr`类型的子表达式。
- `BinarySymExpr`：继承自`BinOpSymExpr`，表示一个二元算术运算的符号值（如加、减、乘、除）。
- `CompareSymExpr`：继承自`BinOpSymExpr`，表示一个比较运算的符号值（如等于、大于、小于等）。
- `RangeSymExpr`：继承自`SymExprBase`，用来表示一个具有范围约束的符号值。它包含一个范围的最小值和最大值（均为`SymExprPtr`）。
- `LocSymExpr`：继承自`SymExprBase`，用来表示一个指针/地址符号值。它包含一个指向`MemoryRegion`的指针。

本项目的一切符号分析都是基于这个类族进行的。通过这种设计，我们可以在运行时根据实际需要动态地创建和使用不同类型的符号值，从而实现灵活的符号执行分析。
详细代码请见[SymExpr.h](/static/include/SymExpr.h)和[SymExpr.cpp](/static/src/SymExpr.cpp)。

除此之外，我们还提供了`SymExprFactory`类来管理和创建`SymExpr`对象。它提供了一个工厂方法来根据不同的类型创建相应的`SymExpr`对象。
提供了简单的缓存机制与符号化简机制，提高性能减少内存开销。
详细代码请见[SymExprFactory.h](/static/include/SymExprFactory.h)和[SymExprFactory.cpp](/static/src/SymExprFactory.cpp)。

以下是`SymExprFactory`的主要代码片段：
```cpp
// SymExprFactory.h
SymExprPtr BinarySimplify(const SymExprPtr& lhs, const SymExprPtr& rhs,
                          BinarySymExpr::Op op) {
    int const_count = 0;
    SymExprPtr new_lhs = nullptr;
    SymExprPtr new_rhs = nullptr;
    ConstType const_value_1 = 0;
    ConstType const_value_2 = 0;

    if (lhs->getKind() == SymExpr::Kind::Const) {
        const_count++;
        const_value_1 = std::static_pointer_cast<ConstSymExpr>(lhs)->getValue();
    } else {
        new_lhs = lhs;
    }

    if (rhs->getKind() == SymExpr::Kind::Const) {
        const_count++;
        if (const_count == 1) {
            const_value_1 =
                std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        } else {
            const_value_2 =
                std::static_pointer_cast<ConstSymExpr>(rhs)->getValue();
        }
    } else {
        if (!new_lhs) {
            new_lhs = rhs;  // 如果 lhs 不是常量，则将 rhs 赋给 new_lhs
        } else {
            new_rhs = rhs;  // 否则将 rhs 赋给 new_rhs
        }
    }

    switch (const_count) {
        case 2:
            // 常量折叠
            return SymExprFactory::getInstance().createConst(
                TwoConst(const_value_1, const_value_2, op));
        case 1:
            // 一个常量，另一个是表达式
            return OneConst(new_lhs, const_value_1, op);
        case 0:  // 两个都是变量，不执行更多的操作了(减少复杂度)
            return std::make_shared<BinarySymExpr>(op, new_lhs, new_rhs);
        default:
            return nullptr;  // 不应该到达这里
    }
}
```

### 5.2 MemoryRegion
![MemoryRegion](/image/static_doc_graphs/MemoryRegion类图.png)

`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体甚至是一块函数代码段。它的设计理念是提供一种灵活的方式来表示和管理程序中的内存区域。我们同样使用了CRTP来减少派生类中的样板代码。

我们提供了以下几种类型：
- `MemoryRegion`：表示一个内存区域的抽象基类，所有内存区域类型都继承自这个类。提供了基本的多态类型接口，如`getKind`。
- `MemoryRegionBase`：一个CRTP模板基类，继承自`MemoryRegion`。它为派生类自动实现`getKind`方法。
- `SymbolicRegion`：继承自`MemoryRegionBase`，用来表示动态分配的内存区域（堆区域）。包含了分配该内存的`malloc`等指令的指针。
- `VarRegion`：继承自`MemoryRegionBase`，用来表示普通的栈变量区域。
- `GlobalRegion`：继承自`MemoryRegionBase`，用来表示全局变量的内存区域。
- `ElementRegion`：继承自`MemoryRegionBase`，用来表示数组或结构体的子区域。其包含了一个`base`指针指向其父区域，以及一个`offset`符号表达式表示相对于父区域的偏移量。
- `FunctionRegion`：继承自`MemoryRegionBase`，用来表示一个函数代码段的内存区域。

详细代码请见[MemoryRegion.h](/static/include/MemoryRegion.h)。

除此之外，我们还提供了`MemoryRegionFactory`类来管理和创建`MemoryRegion`对象。它提供了一个工厂方法来根据不同的类型创建相应的`MemoryRegion`对象。

详细代码请见[MemoryRegionFactory.h](/static/include/MemoryRegionFactory.h)

### 5.3 ProgramState

#### 5.3.1 MIAYC内存模型

MIAYC提供了一种新颖且强大的内存模型机制来管理和表示程序中的符号值和内存区域。我们认为程序中的每个**对象实例**都是**SSA**(Static Single Assignment)的，在创建后不应被修改。每个对象实例都有一个唯一的ID，用来唯一地标识一块内存区域或一个符号值。这个ID在对象创建时生成，并且在整个程序执行过程中保持不变。我们使用cpp中的`shared_ptr`来管理这些对象的生命周期，确保它们在不再需要时被自动释放。

对象实例之间的关系不体现在实例本身中，注意，对象实例是**不可变**的，而是通过**key -> value**的关系图来体现IR变量指向符号变量，指针指向内存，内存储存数据的关系。于是我们使用`ProgramState`来管理这些**可变**的指向关系，如何处理这些关系的转移，便是符号执行分析的核心。

#### 5.3.2 ProgramState设计

![ProgramState](/image/static_doc_graphs/ProgramState类图.png)

`ProgramState`类是符号执行引擎的核心，它代表了程序在特定执行路径上某一点的完整状态。这是一个**持久化**（或写时复制）的数据结构：对状态的修改（如添加约束）会返回一个新的`ProgramState`实例，而不是在原地修改，这对于探索程序的分支路径至关重要。

`ProgramState`主要包含以下几个部分：

-   **Environment (`env_`)**: 一个`BindMap`，用于存储LLVM IR中的值（`llvm::Value*`，如寄存器或变量）到其对应符号表达式（`SymExprPtr`）的映射。这可以看作是符号化的寄存器堆。
-   **Store (`store_`)**: 一个`BindMap`，用于存储内存区域的ID（`IdType`）到其所存数据（`SymExprPtr`）的映射。这代表了符号化的主内存。
-   **Constraints (`constraintHead_`)**: 一个指向约束链表头部的指针。每当分析到一个条件分支时，相应的路径条件（`SymExprPtr`）会被添加到这个链表中。这些约束将被`Solver`用来判断路径的可行性。(本部分详细内容将会在符号执行层中介绍)
-   **Memory Tracking (`mallocatedRegions_`, `freedRegions_`)**: 两个集合，分别用于跟踪已经被动态分配和释放的内存区域（`MemoryRegionPtr`）。这对于检测内存相关的错误（如双重释放、内存泄漏、使用已释放内存）至关重要。
-   **Sub-Region Map (`subRegionMap_`)**: 一个映射，用于维护基内存区域与其子区域（如数组成员或结构体字段）之间的关系，方便进行更精细的内存访问分析。

通过管理这些组件，`ProgramState`为符号执行的状态转移类（`TransferVisitor`）与错误检测类(`Checker`)提供了所有必要的信息，以模拟指令执行并生成后继状态。

详细代码请见[ProgramState.h](/static/include/ProgramState.h)。

### 5.4 WorkItem

![WorkItem](/image/static_doc_graphs/WorkItem类图.png)

`WorkItem`类是符号执行分析的基本工作单元，由`WorkList`进行调度。它封装了在程序特定执行点继续分析所需的所有信息。

`WorkItem`主要包含以下几个部分：

-   **`state`**: 一个指向`ProgramState`的共享指针，代表了当前工作项关联的程序状态。
-   **`workState`**: 一个`WorkItemState`结构体，包含了当前执行的上下文，例如当前的基本块（`BB`）、将要执行的下一条指令的迭代器（`nextIt`）、当前所在的函数（`currFunc`）以及循环头的访问计数（用于防止无限循环）。
-   **`callStack`**: 一个`CallFrame`的栈，用于处理函数调用。每当进入一个新函数时，一个包含调用点信息的`CallFrame`会被压入栈中。当函数返回时，对应的`CallFrame`会被弹出，从而恢复调用者的上下文。

通过这种设计，分析器可以通过创建新的`WorkItem`来探索不同的程序路径（例如，在遇到分支时，会为每个分支创建一个新的`WorkItem`），并有效地管理函数调用，实现过程间分析。

详细代码请见[WorkItem.h](/static/include/WorkItem.h)。

### 5.5 WorkList

![WorkList](/image/static_doc_graphs/WorkList类图.png)

`WorkList`是符号执行引擎的调度器，负责管理和调度所有的`WorkItem`。它采用深度优先搜索（DFS）策略（通过`std::stack`实现）或者广度优先搜索(BFS)策略(通过`std::queue`实现)来探索程序的执行路径。

`WorkList`的主要职责包括：
-   **初始化**: 在分析开始前，通过`initializeGlobals`方法创建并初始化一个`globalInitState_`，该状态包含了程序中所有全局变量的符号化表示。
-   **主循环**: `run`方法是分析的入口点。它从指定的函数（默认为`main`）开始，创建一个初始的`WorkItem`并将其推入工作栈中，然后进入主循环。
-   **调度**: 在主循环中，`WorkList`不断从栈顶取出`WorkItem`进行处理。它会区分普通基本块和循环头，并调用相应的方法（`processWorkItem`或`processLoopHeader`）进行处理。
-   **状态转移**: `WorkList`持有一个`TransferVisitor`实例。在处理`WorkItem`时，它会遍历基本块中的每条指令，并调用`TransferVisitor`来模拟指令执行，更新程序状态，并生成后继的`WorkItem`。
-   **循环处理**: 为了防止无限循环，`WorkList`会检测循环头。当一个循环的执行次数超过预设阈值时，它会停止在该路径上继续展开循环，而是直接将循环出口块作为新的`WorkItem`加入工作列表，这是一种简单的循环边界处理策略。
-   **上下文管理**: `WorkList`还负责缓存如`DominatorTree`和`LoopInfo`等分析结果，避免重复计算。
-   **求解器管理**: `WorkList`持有一个`Solver`实例，通过不可变约束链+按需构建求解器来高性能地处理路径条件的可行性检查。`WorkList`提供`getSolver`方法为需要进行路径求解的组件(例如`Checker`,`TransferVisitor`)提供访问求解器的接口。

通过这种方式，`WorkList`驱动整个符号执行过程，系统地探索程序状态空间。

详细代码请见[WorkList.h](/static/include/WorkList.h)和[WorkList.cpp](/static/src/WorkList.cpp)。

以下为部分代码示例：
```cpp
// WorkList.cpp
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
```

这段代码描述了`WorkList`如何处理一个`WorkItem`。它首先同步求解器的状态，然后遍历基本块中的每条指令，调用`TransferVisitor`来处理指令。如果`TransferVisitor`返回`true`，则表示需要退出当前基本块的处理，这通常发生在遇到函数调用、分支或返回指令时，否则继续处理下一条指令。

### 5.6 TransferVisitor

![TransferVisitor](/image/static_doc_graphs/TransferVisitor类图.png)

`TransferVisitor` 是符号执行引擎的状态转移核心。它继承自 LLVM 的 `InstVisitor`，利用访问者模式为每种 LLVM IR 指令提供一个专门的处理函数（`visitXxxInst`）。`WorkList` 在处理 `WorkItem` 时，会遍历基本块中的每条指令，并调用 `TransferVisitor::visitInst` 来分发处理。

#### 5.6.1 设计理念

1.  **指令驱动的状态转移**：`TransferVisitor` 的核心职责是模拟单条指令的执行效果，并更新当前的 `ProgramState`。例如，`visitBinaryOperator` 会创建一个 `BinarySymExpr` 来表示算术运算的结果，并将其与目标寄存器绑定在 `ProgramState` 的 `env_` 中。
2.  **与核心组件的协作**：
    *   **WorkList**: `TransferVisitor` 持有对 `WorkList` 的引用，以便在遇到分支、函数调用或返回时，能够创建新的 `WorkItem` 并将其添加到工作列表中，从而实现对程序多条路径的探索和过程间分析。
    *   **Checker**: 在处理内存访问指令（如 `load`, `store`）之前，`TransferVisitor` 会调用 `Checker` 的静态方法，传入当前的程序状态和指针表达式，以检查是否存在空指针解引用、堆溢出等潜在错误。
    *   **ProgramState**: 所有的状态转移操作最终都体现在对 `ProgramState` 的修改上，包括更新变量绑定 (`env_`)、内存存储 (`store_`) 和路径约束 (`constraintHead_`)。
3.  **控制流管理**：对于改变控制流的指令（如 `br`, `switch`, `call`, `ret`），`TransferVisitor` 不仅会生成后继状态，还会通过一个内部标志 `exit_item_` 通知 `WorkList` 停止处理当前基本块中的后续指令，因为执行流已经转移。

#### 5.6.2 核心功能

-   **数据操作指令** (`visitLoadInst`, `visitStoreInst`, `visitBinaryOperator`): 模拟数据的加载、存储和计算，更新 `ProgramState` 中的变量和内存。
-   **内存分配指令** (`visitAllocaInst`): 为栈分配创建一个 `VarRegion`，并将其地址绑定到对应的 LLVM 值。
-   **指针计算指令** (`visitGetElementPtrInst`): 计算指针偏移，创建一个 `ElementRegion` 来表示对数组或结构体成员的访问。
-   **控制流指令** (`visitBranchInst`, `visitSwitchInst`): 根据条件，为不同的分支创建新的 `ProgramState`（添加相应的路径约束），并生成新的 `WorkItem`。
-   **函数调用指令** (`visitCallInst`, `visitReturnInst`): 通过 `WorkItem` 的 `callStack` 管理函数调用栈。`visitCallInst` 会为被调函数创建一个新的 `WorkItem` 以进行内联分析；`visitReturnInst` 则会从调用栈中恢复调用者的状态，并处理返回值。

通过这种方式，`TransferVisitor` 将对单条指令的微观分析，转化为对整个程序状态空间的宏观探索。

以下为`TransferVisitor`的部分代码示例，展示了如何处理加载指令并进行内存安全检查：

```cpp
// TransferVisitor.cpp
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
    uint64_t access_size = workList_.DL.getTypeStoreSize(value_type);
    auto access_size_expr = createConst(access_size);

    if (!PtrChecker::checkLoadPtr(*ps_, workList_.getSolver(), ptr_expr,
                                  load_inst, access_size_expr))
        return;
    // Load the value from the location pointed to by ptr
    auto loc = getLocFromPtr(ptr_expr);
    auto loc_expr = ps_->storeLookup(loc);
    if (!loc_expr) {
        CheckerResult result =
            CheckerResult::GenWarning(Error::LoadFromUninitializedMemory);
        RecordResult(load_inst, result);
        LOG_INFO("[handleLoad] Load from uninitialized memory at {}",
                 getInstructionWithDebugInfo(load_inst));
        // 给value绑定一个不确定的值
        loc_expr = ps_->value2SymExprOrNew(ptr);
        ps_->storeBind(loc, loc_expr);
        ps_->envBind(value, loc_expr);
        return;
    }
    // Bind the loaded value to the value variable
    ps_->envBind(value, loc_expr);
}
```

详细代码请见[TransferVisitor.h](/static/include/TransferVisitor.h)和[TransferVisitor.cpp](/static/src/TransferVisitor.cpp)。

### 5.7 Checker

![Checker](/image/static_doc_graphs/PtrChecker类图.png)

`Checker`模块是静态分析引擎的错误检测核心。它负责在符号执行过程中，根据当前的程序状态（`ProgramState`）和路径约束，检查是否存在各种内存安全问题。`Checker`被设计为一个无状态的工具类（`PtrChecker`），提供一系列静态方法，供`TransferVisitor`在处理不同指令时调用。

#### 5.7.1 设计理念

1.  **无状态工具类**：`PtrChecker`的所有方法都是静态的，它不维护自身的状态。所有的检查都依赖于传入的`ProgramState`和`Solver`。这种设计使得`Checker`易于在项目的任何地方（主要是`TransferVisitor`中）按需调用，而无需管理其生命周期。
2.  **标志驱动的检查**：通过`CheckFlag`（如`UseAfterFreeFlag`, `DoubleFreeFlag`, `HeapOverflowFlag`），调用者可以精确地指定需要对一个指针执行哪些检查。例如，`load`指令需要检查“使用已释放内存”和“堆溢出”，而`free`指令则需要检查“双重释放”。
3.  **与求解器（Solver）的深度集成**：对于路径敏感的检查，如堆溢出，`Checker`会构建一个代表错误条件的符号表达式（例如 `offset + accessSize > region.size`），然后调用`Solver::checkFeasible`来判断在当前路径约束下，该错误条件是否可能成立。这大大提高了检查的准确性，避免了对不可达路径的误报。

#### 5.7.2 核心功能

`PtrChecker`提供了一个统一的入口`checkPointer`，并根据传入的`CheckFlag`分发到具体的检查函数：

-   **空指针解引用 (`checkNullPtr`)**: 检查指针表达式是否可能为`null`。这是所有指针解引用操作（如`load`, `store`）前必须进行的基础检查。
-   **使用已释放内存 (`checkUseAfterFree`)**: 通过查询`ProgramState`中的`freedRegions_`集合，判断指针指向的内存区域（`MemoryRegion`）是否已经被释放。对于`ElementRegion`，它会递归检查其基区域。
-   **双重释放/非法释放 (`checkFree`)**: 在处理`free`调用时，首先检查指针指向的是否为堆内存（`SymbolicRegion`），否则为非法释放。然后，检查该区域是否已在`freedRegions_`集合中，若是则为双重释放。
-   **堆溢出 (`recursiveCheckHeapOverflow`)**: 这是最复杂的检查之一。它会构建符号表达式来比较访问偏移量（`cumulativeOffset`）加上访问大小（`accessSize`）是否超出了内存区域的边界（`region->size`）。然后利用`Solver`判断此溢出条件是否可行。该检查会递归地处理嵌套的`ElementRegion`，累加偏移量。
-   **内存泄漏 (`checkMemoryLeak`)**: 在分析路径结束时（如函数返回或程序退出），此方法被调用。它会遍历`ProgramState`中所有已分配但尚未释放的内存区域（`mallocatedRegions_`），并报告为内存泄漏。

以下为`recursiveCheckHeapOverflow`的部分代码示例，展示了其如何与`Solver`协作：

```cpp
// Checker.cpp
CheckerResult PtrChecker::recursiveCheckHeapOverflow(
    Solver& solver, const MemoryRegionPtr& region, const SymExprPtr& accessSize,
    SymExprPtr cumulativeOffset) {

    // ... 初始化 cumulativeOffset ...

    auto off_add_access = SymExprFactory::createBinary(
        cumulativeOffset, accessSize, BinarySymExpr::Op::Add);
    auto size = region->size;

    // 构造溢出条件: offset + access > size
    auto size_check = SymExprFactory::createCompare(off_add_access, size,
                                                    CompareSymExpr::Op::Gt);
    // 使用Solver检查该条件在当前路径下是否可满足
    if (solver.checkFeasible(size_check)) {
        // ... 根据配置报告警告或错误 ...
        return CheckerResult::GenError(Error::HeapOverflow);
    }
    
    // ... 检查下溢 ...

    // 如果是ElementRegion, 递归检查其父区域
    if (region->getKind() == MemoryRegion::Kind::Element) {
        // ... 累加偏移量并递归调用 ...
    }
    return CheckerResult::GenSuccess();
}
```

通过这种模块化的设计，`Checker`为MIAYC静态分析器提供了强大而灵活的内存错误检测能力。

详细代码请参考[Checker.h](/static/include/Checker.h)和[Checker.cpp](/static/src/Checker.cpp)。


## 6. Symbolic Execution Layer

符号执行层的核心任务是**路径可行性分析**。在符号执行过程中，每当遇到一个条件分支，程序状态就会分裂，并为每个分支添加相应的路径约束。符号执行层负责管理这些约束，并利用SMT（Satisfiability Modulo Theories）求解器来判断某条路径是否是可达的（feasible）。这对于剪枝不可达路径、提高分析效率以及精确判断错误条件至关重要。

### 6.1 不可变约束链与按需同步

为了高效地管理不同执行路径的约束，我们没有为每个`ProgramState`都维护一个独立的求解器实例，因为这会带来巨大的内存和性能开销。相反，我们采用了以下设计：

1.  **不可变约束链 (`ConstraintNode`)**: 每个`ProgramState`通过`constraintHead_`指针指向一个`ConstraintNode`链表的头部。这个链表是**不可变的（immutable）**或**持久化的（persistent）**。当从一个状态派生出新状态并添加新约束时，我们会创建一个新的`ConstraintNode`，其`parent`指针指向旧的链表头，从而共享历史约束，实现了写时复制（Copy-on-Write）。这形成了一个**约束树（Constraint Tree）**。

2.  **全局求解器与按需同步 (`Solver::synTo`)**: 整个分析过程共享一个`Solver`实例。当需要对某个`ProgramState`的路径进行可行性检查时，`WorkList`会调用`Solver::synTo`方法。该方法会高效地将求解器的内部状态与目标`ProgramState`的约束链同步。它通过查找当前求解器状态与目标约束链在约束树上的**最近公共祖先（LCA）**，只对差异部分进行`pop`和`push`操作，避免了从头构建整个约束集的开销。

![Solver](/image/static_doc_graphs/Solver类图.png)

#### 6.1.1 Solver

`Solver`类封装了Z3 SMT求解器的实例。它的核心是`synTo`方法，实现了上述的按需同步逻辑，极大地提升了性能。`checkFeasible`方法则用于提供查询当前路径或临时添加的表达式是否可满足的接口。

#### 6.1.2 SymbolCache

`SymbolCache`是`SymExpr`和Z3表达式之间的桥梁。它负责将我们的符号表达式（`SymExpr`）递归地转换为Z3能够理解的`z3::expr`格式，并缓存转换结果，避免了对同一个`SymExpr`的重复转换。

#### 6.1.3 ConstraintNode

一个简单的持久化数据结构，包含一个约束（`SymExprPtr`）和一个指向父节点的指针（`parent`），构成了不可变的约束链表（即约束树的一条路径）。

### 6.2 工作流程

`Solver`的`synTo`机制是性能的关键。下面的序列图展示了当`WorkList`在不同执行路径之间切换时，`Solver`如何高效地同步其状态。

![Solver](/image/static_doc_graphs/Solver工作流.png)

这个流程清晰地展示了`Solver`如何通过`pop`回退到公共祖先（约束`C1`），再`push`新的分支约束（`C4`），而不是每次都从头开始构建。

详细代码请参考[Solver.h](/static/include/Solver.h)、[Solver.cpp](/static/src/Solver.cpp)和[SymbolCache.h](/static/include/SymbolCache.h)。

## 7. Function Summary Layer

![](/image/static_flowchart/SummaryLayer流程图.png)

在进行全程序分析时，符号执行引擎不可避免地会遇到对库函数（如 `malloc`, `strcpy`）或外部函数的调用，这些函数的源码通常是不可见的。Function Summary Layer 的核心任务就是解决这个问题。它通过提供一系列预定义的“函数模型”（Function Models）来模拟这些外部调用的行为，而不是尝试对它们进行深度分析（内联）。这种方法极大地提高了分析的效率和可扩展性，使得分析器能够专注于用户代码本身。

### 7.1 设计理念

1.  **行为建模**: 对于每个关心的库函数，我们不关心其内部实现细节，只关心它对程序状态（内存、变量）的影响。例如，`malloc` 的模型就是“分配一块指定大小的内存区域，并返回其地址”，而 `strcpy` 的模型是“将源地址的字节序列复制到目标地址，并检查可能存在的缓冲区溢出”。
2.  **可扩展的注册机制**: 系统采用单例模式的 `FunctionModelManager`，它维护一个从函数名到其处理函数（`FunctionModelHandler`）的映射。这使得添加对新库函数的支持变得非常简单，只需编写一个新的处理函数并注册它即可。
3.  **与核心引擎解耦**: 函数模型作为独立的处理器，被 `TransferVisitor` 在遇到外部函数调用时调用。模型本身直接操作 `ProgramState` 和 `Solver`，与符号执行的核心逻辑保持清晰的界限。

### 7.2 核心组件

-   **`FunctionModelManager`**: 一个单例类，作为所有函数模型的中心枢纽。它在初始化时会注册一系列标准库函数（如内存操作、字符串操作、I/O函数）的模型。当 `TransferVisitor` 遇到外部调用时，会请求 `FunctionModelManager` 来处理。
-   **`FunctionModelHandler`**: 一个 `std::function` 类型，定义了所有函数模型处理器的统一接口。它接收当前的调用指令、程序状态和求解器作为参数，并直接修改程序状态以模拟函数的执行效果。

### 7.3 工作流程

![FunctionModel](/image/static_doc_graphs/FunctionModel类图.png)

1.  `TransferVisitor` 在处理 `visitCallInst` 时，判断被调用的函数是否为外部函数（即只有声明，没有函数体）。
2.  如果是外部函数，`TransferVisitor` 会调用 `FunctionModelManager::getInstance().handleCall()`。
3.  `FunctionModelManager` 根据函数名查找已注册的 `FunctionModelHandler`。
4.  如果找到匹配的模型，则执行该处理函数。例如，若调用的是 `malloc`，则执行 `handleMalloc`，它会创建一个 `SymbolicRegion` 来代表新分配的堆内存，并更新 `ProgramState`。
5.  处理函数执行完毕后，`handleCall` 返回 `true`，告知 `TransferVisitor` 该调用已被成功建模，无需进一步处理。
6.  如果未找到模型，`handleCall` 返回 `false`，`TransferVisitor` 可能会跳过此调用或进行保守处理。

以下是 `handleMalloc` 和 `handleFree` 的代码示例，展示了模型如何与 `ProgramState` 和 `Checker` 交互：

```cpp
// LibFunc.cpp
void handleMalloc(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                  Solver&) {
    Value* size = callInst->getArgOperand(0);
    auto size_expr = ps_->value2SymExpr(size);
    // 为 malloc 创建一个新的符号区域
    auto region = MemoryRegionFactory::createSymbolic(callInst, size_expr);
    // 为 malloc 返回的指针创建一个新的 LocSymExpr
    auto ptr_expr = SymExprFactory::createLoc(region);
    // 将指针绑定到环境中
    ps_->envBind(callInst, ptr_expr);
    // 将区域添加到已分配区域集合中
    ps_->setMalloced(region);
}

void handleFree(llvm::CallInst* callInst, ProgramState::ProgramStatePtr& ps_,
                Solver& solver) {
    Value* ptr = callInst->getArgOperand(0);
    auto ptr_expr = ps_->envLookup(ptr);

    // 检查指针的有效性（如双重释放）
    if (!PtrChecker::checkFreePtr(*ps_, solver, ptr_expr, callInst, nullptr))
        return;
    
    auto loc = getLocFromPtr(ptr_expr);
    auto symbolic_region = std::dynamic_pointer_cast<SymbolicRegion>(loc);
    // 将区域标记为已释放
    ps_->setFreed(symbolic_region);
}
```

通过这种方式，Function Summary Layer 为处理复杂的标准库和外部依赖提供了一个高效且可维护的解决方案。

详细代码请参考[LibFunc.h](/static/include/LibFunc.h)和[LibFunc.cpp](/static/src/LibFunc.cpp)。


## 8. Error Collection & Report Layer

这是静态分析流程的最后一层，负责将符号执行过程中收集到的原始数据转化为有价值的洞见。其核心任务有两个：
1.  **错误聚合与报告生成**：在符号执行探索了程序的多条路径后，本层会聚合每条指令在所有路径上的执行情况和检测到的潜在错误/警告，并生成一份详尽、易于理解的分析报告。
2.  **元数据生成与嵌入**：根据聚合的错误统计数据和用户配置的规则，为可能存在风险的指令计算出一个“风险等级”，并将其作为元数据（Metadata）嵌入到LLVM IR中。这些元数据将指导下游的动态分析工具进行更具针对性的插桩，实现动静结合的分析策略。

### 8.1 设计理念

1.  **状态收集与分析分离**：我们将错误信息的收集与最终的分析报告解耦。在符号执行过程中，`Checker`等模块只负责“记录”事件（指令执行、发现错误），而无需关心这些事件最终如何被解读。所有记录都由一个中心化的`InstructionStateManager`管理。
2.  **路径聚合统计**：我们的分析器不仅仅是报告“是否存在”一个错误，而是统计在所有可达路径中，一条指令触发特定错误的“频率”。这种统计学视角能更好地衡量一个潜在问题的严重性。
3.  **规则驱动的风险评估**：我们将“如何根据统计数据判断风险等级”的逻辑抽象为一套可配置的规则（`MetadataRuleConfig`）。用户可以根据需求调整阈值，例如“错误率超过20%即为高风险”，这使得分析策略非常灵活。

### 8.2 核心组件

![InstructionState](/image/static_doc_graphs/Analyzer类图.png)

-   **`InstructionState`**: 一个基础数据结构，用于存储单条指令的所有分析信息，包括总执行次数（`executionCount`）以及各种错误和警告的发生次数（`errorCounts`, `warningCounts`）。
-   **`InstructionStateManager`**: 一个单例管理器，维护从`llvm::Instruction*`到其对应`InstructionState`的全局映射。在符号执行的任何阶段，都可以通过`RecordEXE`和`RecordResult`宏方便地记录指令的执行和检查结果。
-   **`Analyzer`**: 负责最终分析和输出的类。它从`InstructionStateManager`获取数据，然后根据内置逻辑生成人类可读的报告，并根据`MetadataRuleConfig`中的规则为指令添加机器可读的元数据。

### 8.3 工作流程

![](/image/static_flowchart/AnalysisLayer流程图.png)

1.  **数据收集**：在`WorkList`驱动的符号执行过程中，`TransferVisitor`和`Checker`在处理指令或发现问题时，会调用`InstructionStateManager`的`recordInstructionExecution`和`recordInstructionResult`方法。这些调用被封装在`RecordEXE`和`RecordResult`宏中，用于更新对应指令的`InstructionState`。
2.  **报告生成**：符号执行结束后，主程序会创建一个`Analyzer`实例。调用`analyzer.generateMemoryInstructionsReport()`会遍历模块中的所有函数和指令，对那些有错误/警告记录的指令，生成格式化的文本报告，并输出到控制台或指定文件。
3.  **元数据嵌入**：调用`Analyzer::addMetadata()`会再次遍历所有指令。对于每条指令，它会：
    a. 从`InstructionStateManager`获取其`InstructionState`。
    b. 调用内部的`generateMetadata`函数，该函数根据`Config`中的规则（如错误率阈值）将统计数据转换为一个`MetadataType`枚举值（如`Dangerous`, `DubiousForFirstNTime`）。
    c. 将计算出的`MetadataType`和相关参数（如检查次数`N`）作为LLVM元数据附加到指令上。
4.  **产物输出**：最终，分析器会输出两份产物：一份是给开发者看的分析报告（.txt），另一份是嵌入了元数据的新LLVM IR文件（.ll），供下游工具使用。

以下代码展示了`Analyzer`如何根据统计数据和配置规则决定元数据类型：
```cpp
// Analyzer.cpp
Metadata generateMetadata(const InstructionState& state,
                          const MetadataRuleConfig& config) {
    // ... 计算关心的总错误数和总警告数 ...
    int total_errors = ...;
    int total_warnings = ...;
    int execution_times = state.executionCount;

    Metadata m{MetadataType::Safe, 0};

    // 1. 错误占比高 -> Dangerous
    if (total_errors > 0 &&
        (static_cast<double>(total_errors) / execution_times) >
            config.error_dangerous_threshold_ratio) {
        m.type = MetadataType::Dangerous;
    }
    // 2. 存在错误但占比不高 -> DubiousForFirstNTime
    else if (total_errors > 0) {
        m.type = MetadataType::DubiousForFirstNTime;
        m.N = config.error_dubious_first_n_times;
    }
    // 3. 无错误，但有警告
    else if (total_warnings > 0) {
        double warning_ratio = static_cast<double>(total_warnings) / execution_times;
        // 根据警告比例细分为 Dangerous, DubiousForFirstNTime, DubiousForProbN
        // ...
    }
    return m;
}
```
这段逻辑清晰地体现了如何将原始的统计数据（执行次数、错误次数）通过可配置的业务规则，转化为对下游工具更具指导意义的风险等级。

详细代码请参考[Analyzer.h](/static/include/Analyzer.h)、[Analyzer.cpp](/static/src/Analyzer.cpp)、[InstructionStateManager.h](/static/include/InstructionStateManager.h)和[InstructionState.h](/static/include/InstructionState.h)。

## 9. 完成项与不足

### 9.1 完成项

- [X] **分层的模块化架构**: 成功将系统划分为前端IR读取、程序状态分析、符号执行、函数摘要和错误报告五个层次，各层职责清晰，耦合度低。
- [X] **完整的符号执行引擎**: 成功构建了以`WorkList`为调度核心，以持久化`ProgramState`为状态载体，以`TransferVisitor`为状态转移函数的符号执行引擎，能够探索程序的多条执行路径。
- [X] **健壮的核心数据模型**: 设计并实现了`SymExpr`和`MemoryRegion`两个可扩展的CRTP多态基类，能够精确地建模程序中的符号值和内存区域，并提供了`Factory`类进行统一创建和简化。
- [X] **路径敏感的内存安全检查**: 实现了`Checker`模块，能够利用SMT求解器进行路径敏感的检查，可检测包括空指针解引用、堆溢出、使用已释放内存（Use-After-Free）、双重释放和内存泄漏在内的多种内存安全问题。
- [X] **高效的SMT求解器集成**: 设计并实现了基于不可变约束树和按需同步的`Solver`，通过`synTo`机制高效地管理Z3求解器的状态，避免了在路径切换时重复构建约束，显著提升了性能。
- [X] **可扩展的函数摘要层**: 建立了`FunctionModelManager`，通过行为建模的方式模拟了`malloc`、`free`、`strcpy`等一系列常用库函数的行为，使得分析能够跨越这些不透明的函数调用。
- [X] **跨路径的错误统计与报告**: 实现了`InstructionStateManager`，能够聚合单条指令在所有可达路径上的执行次数和错误/警告发生频率，并由`Analyzer`生成详尽的文本分析报告。
- [X] **动静结合的元数据生成**: `Analyzer`能够根据可配置的规则（`MetadataRuleConfig`），将统计分析结果转化为`Dangerous`、`Dubious`等风险等级，并将其作为LLVM元数据嵌入到输出的IR文件中，为下游动态分析工具提供精确指导。
- [X] **灵活的配置系统**: 提供了`Config`单例，允许用户通过配置文件或代码轻松调整循环展开次数、日志级别、元数据生成阈值等关键分析参数。
- [X] **完善的过程间分析**: 通过`WorkItem`中的`callStack`机制，实现了对函数调用的内联分析和上下文恢复，能够处理多层函数调用。

### 9.2 不足与展望

结合[测试文档](./MIAYC-static测试文档.md)与上文分析，我们总结了当前系统的不足之处，并提出了未来的改进方向：

- [ ] **路径爆炸问题**: 当前采用的循环展开次数限制是应对路径爆炸的基础策略，但对于分支密集型或深度递归的复杂程序，仍然可能面临状态空间爆炸的挑战。未来可以探索更高级的路径剪枝策略或状态合并技术。
- [ ] **求解器性能瓶颈**: 尽管有`synTo`优化，但在处理包含复杂指针运算或大量约束的路径时，SMT求解本身仍可能成为性能瓶颈。未来可以考虑引入更高效的求解器或改进现有求解器的使用方式。
- [ ] **不完整的函数模型**: 函数模型库虽然覆盖了常用函数，但远未完备。遇到未建模的库函数或系统调用时，分析的精度和完整性会受到影响。未来需要持续扩展函数模型库，尤其是针对特定领域（如网络、文件I/O）的函数。
- [ ] **循环处理的局限性**: 采用固定迭代次数的循环处理方式较为粗糙，无法发现需要更多迭代次数才能触发的错误，也无法生成更通用的循环摘要或不变量。未来可以考虑引入更智能的循环处理策略，如基于符号执行的循环泛化(Widening)。
- [ ] **缺乏并发支持**: 当前模型完全针对单线程程序设计，未来可考虑扩展多线程支持。
- [ ] **对外部环境交互的建模有限**: 分析主要集中在内存操作。对于文件I/O、网络通信等与外部环境交互的行为，目前缺乏建模，限制了对特定类型应用的分析能力。
