# MIAYC Static Analyzer开发文档

## 1. 总体介绍

MIAYC Static Analyzer是MIAYC项目的静态分析部分，为整个项目提供了以下功能：
1. **充当项目的前端**。接收用户输入的代码和配置，进行符号执行静态分析，输出初步分析报告，并将经过特殊标记的IR传递给动态分析部分。
2. **提供符号执行静态分析**。使用LLVM IR进行符号执行静态分析，能够对代码进行深度分析，识别潜在的内存问题。
3. **提供与动态分析部分的接口**。将分析结果传递给动态分析部分，供其进行进一步的内存检测。
4. **提供用户友好的配置选项**。允许用户自定义分析规则和范围，满足不同场景的需求。
5. **提供完整的日志和报告功能**。生成详细的分析日志和报告，帮助用户理解代码中的潜在问题。

项目的主要目标是实现高性能、高准确度的静态分析，并与动态分析部分无缝集成。其整体架构如下图所示：

![静态架构](../image/静态架构.png)

本文档将分别介绍图示五个模块的设计思路，并提供相关的代码实现和使用示例。

## 2. 工作流程

大体工作流程如下：

![工作流程](../image/静态流程图.png)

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

## Program State Analysis Layer

这一层是静态分析的核心模块几乎所有工作都在这一层进行，我们使用`WorkList`,`WorkItem`,`ProgramState`三个核心类来组织和管理程序状态分析,由`TransferVisitor`和可扩展的`FunctionModelManager`(隶属于Function Summary Layer)来进行状态转移，由`Checker`来进行内存问题的分析，我们将会详细讨论这部分的设计思路和实现细节。

在介绍这两个核心类之前，我们先介绍一下本项目符号执行的基础类：`SymExpr`与`MemoryRegion`。这两个类分别是对程序中抽象符号值的建模和内存的建模。
`SymExpr`类用于表示程序中的符号值，它可以是一个变量、常量或指针。`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体甚至是一段函数代码段。

### SymExpr

![SymExpr](../image/SymExpr类图.png)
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
详细代码请见[SymExpr.h](../static/include/SymExpr.h)和[SymExpr.cpp](../static/src/SymExpr.cpp)。

除此之外，我们还提供了`SymExprFactory`类来管理和创建`SymExpr`对象。它提供了一个工厂方法来根据不同的类型创建相应的`SymExpr`对象。
提供了简单的缓存机制与符号化简机制，提高性能减少内存开销。
详细代码请见[SymExprFactory.h](../static/include/SymExprFactory.h)和[SymExprFactory.cpp](../static/src/SymExprFactory.cpp)。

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

### MemoryRegion
![MemoryRegion](../image/MemoryRegion类图.png)

`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体甚至是一块函数代码段。它的设计理念是提供一种灵活的方式来表示和管理程序中的内存区域。我们同样使用了CRTP来减少派生类中的样板代码。

我们提供了以下几种类型：
- `MemoryRegion`：表示一个内存区域的抽象基类，所有内存区域类型都继承自这个类。提供了基本的多态类型接口，如`getKind`。
- `MemoryRegionBase`：一个CRTP模板基类，继承自`MemoryRegion`。它为派生类自动实现`getKind`方法。
- `SymbolicRegion`：继承自`MemoryRegionBase`，用来表示动态分配的内存区域（堆区域）。包含了分配该内存的`malloc`等指令的指针。
- `VarRegion`：继承自`MemoryRegionBase`，用来表示普通的栈变量区域。
- `GlobalRegion`：继承自`MemoryRegionBase`，用来表示全局变量的内存区域。
- `ElementRegion`：继承自`MemoryRegionBase`，用来表示数组或结构体的子区域。其包含了一个`base`指针指向其父区域，以及一个`offset`符号表达式表示相对于父区域的偏移量。
- `FunctionRegion`：继承自`MemoryRegionBase`，用来表示一个函数代码段的内存区域。

详细代码请见[MemoryRegion.h](../static/include/MemoryRegion.h)。

除此之外，我们还提供了`MemoryRegionFactory`类来管理和创建`MemoryRegion`对象。它提供了一个工厂方法来根据不同的类型创建相应的`MemoryRegion`对象。

详细代码请见[MemoryRegionFactory.h](../static/include/MemoryRegionFactory.h)

### MIAYC内存模型

MIAYC提供了一种新颖且强大的内存模型机制来管理和表示程序中的符号值和内存区域。我们认为程序中的每个**对象实例**都是**SSA**(Static Single Assignment)的，在创建后不应被修改。每个对象实例都有一个唯一的ID，用来唯一地标识一块内存区域或一个符号值。这个ID在对象创建时生成，并且在整个程序执行过程中保持不变。我们使用cpp中的`shared_ptr`来管理这些对象的生命周期，确保它们在不再需要时被自动释放。

对象实例之间的关系不体现在实例本身中，注意，对象实例是**不可变**的，而是通过**key -> value**的关系图来体现IR变量指向符号变量，指针指向内存，内存储存数据的关系。于是我们使用`ProgramState`来管理这些**可变**的指向关系，如何处理这些关系的转移，便是符号执行分析的核心。


### ProgramState

![ProgramState](../image/ProgramState类图.png)

`ProgramState`类是符号执行引擎的核心，它代表了程序在特定执行路径上某一点的完整状态。这是一个**持久化**（或写时复制）的数据结构：对状态的修改（如添加约束）会返回一个新的`ProgramState`实例，而不是在原地修改，这对于探索程序的分支路径至关重要。

`ProgramState`主要包含以下几个部分：

-   **Environment (`env_`)**: 一个`BindMap`，用于存储LLVM IR中的值（`llvm::Value*`，如寄存器或变量）到其对应符号表达式（`SymExprPtr`）的映射。这可以看作是符号化的寄存器堆。
-   **Store (`store_`)**: 一个`BindMap`，用于存储内存区域的ID（`IdType`）到其所存数据（`SymExprPtr`）的映射。这代表了符号化的主内存。
-   **Constraints (`constraintHead_`)**: 一个指向约束链表头部的指针。每当分析到一个条件分支时，相应的路径条件（`SymExprPtr`）会被添加到这个链表中。这些约束将被`Solver`用来判断路径的可行性。(本部分详细内容将会在符号执行层中介绍)
-   **Memory Tracking (`mallocatedRegions_`, `freedRegions_`)**: 两个集合，分别用于跟踪已经被动态分配和释放的内存区域（`MemoryRegionPtr`）。这对于检测内存相关的错误（如双重释放、内存泄漏、使用已释放内存）至关重要。
-   **Sub-Region Map (`subRegionMap_`)**: 一个映射，用于维护基内存区域与其子区域（如数组成员或结构体字段）之间的关系，方便进行更精细的内存访问分析。

通过管理这些组件，`ProgramState`为符号执行的状态转移类（`TransferVisitor`）与错误检测类(`Checker`)提供了所有必要的信息，以模拟指令执行并生成后继状态。

详细代码请见[ProgramState.h](../static/include/ProgramState.h)。

### WorkItem

![WorkItem](../image/WorkItem类图.png)

`WorkItem`类是符号执行分析的基本工作单元，由`WorkList`进行调度。它封装了在程序特定执行点继续分析所需的所有信息。

`WorkItem`主要包含以下几个部分：

-   **`state`**: 一个指向`ProgramState`的共享指针，代表了当前工作项关联的程序状态。
-   **`workState`**: 一个`WorkItemState`结构体，包含了当前执行的上下文，例如当前的基本块（`BB`）、将要执行的下一条指令的迭代器（`nextIt`）、当前所在的函数（`currFunc`）以及循环头的访问计数（用于防止无限循环）。
-   **`callStack`**: 一个`CallFrame`的栈，用于处理函数调用。每当进入一个新函数时，一个包含调用点信息的`CallFrame`会被压入栈中。当函数返回时，对应的`CallFrame`会被弹出，从而恢复调用者的上下文。

通过这种设计，分析器可以通过创建新的`WorkItem`来探索不同的程序路径（例如，在遇到分支时，会为每个分支创建一个新的`WorkItem`），并有效地管理函数调用，实现过程间分析。

详细代码请见[WorkItem.h](../static/include/WorkItem.h)。

### WorkList

```mermaid
classDiagram
    class WorkList {
        -stack~WorkItem~ workList_
        -Solver solver_
        -TransferVisitor transferVisitor_
        -ProgramStatePtr globalInitState_
        +run(start_name)
        +addWork(...)
        +getSolver() Solver&
        +isFeasible() bool
    }

    class WorkItem {
        <<concept>>
    }

    class Solver {
        <<concept>>
    }

    class TransferVisitor {
        <<concept>>
    }
    
    class ProgramState {
        <<concept>>
    }

    WorkList o-- "1" Solver : owns
    WorkList o-- "1" TransferVisitor : owns
    WorkList "1" *-- "0..*" WorkItem : manages in stack
    WorkList o-- "1" ProgramState : globalInitState_
    TransferVisitor ..> WorkList : uses
```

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

详细代码请见[WorkList.h](../static/include/WorkList.h)和[WorkList.cpp](../static/src/WorkList.cpp)。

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

## Symbolic Execution Layer

## Function Summary Layer

## Error Collection & Report Layer