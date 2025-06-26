# MIAYC Static Analyzer开发文档

## 1. 总体介绍

MIAYC Static Analyzer是MIAYC项目的静态分析部分，为整个项目提供了以下功能：
1. **充当项目的前端**。接收用户输入的代码和配置，进行符号执行静态分析，输出初步分析报告，并将经过特殊标记的IR传递给动态分析部分。
2. **提供符号执行静态分析**。使用LLVM IR进行符号执行静态分析，能够对代码进行深度分析，识别潜在的内存问题。
3. **提供与动态分析部分的接口**。将分析结果传递给动态分析部分，供其进行进一步的内存检测。
4. **提供用户友好的配置选项**。允许用户自定义分析规则和范围，满足不同场景的需求。
5. **提供完整的日志和报告功能**。生成详细的分析日志和报告，帮助用户理解代码中的潜在问题。

项目的主要目标是实现高效、准确的静态分析，并与动态分析部分无缝集成。其整体架构如下图所示：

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

这一层是静态分析的核心模块，我们使用`WorkList`,`WorkItem`,`ProgramState`三个核心类来组织和管理程序状态分析。我们将会详细讨论这部分的设计思路和实现细节。

在介绍这两个核心类之前，我们先介绍一下本项目符号执行的基础类：`SymExpr`与`MemoryRegion`。这两个类分别是对程序中抽象符号值的建模和内存的建模。
`SymExpr`类用于表示程序中的符号值，它可以是一个变量、常量或指针。`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体甚至是一段函数代码段。

### SymExpr

![SymExpr](../image/SymExpr类图.png)

`SymExpr`类的设计理念参考CSA中的`SVal`类，旨在提供一种灵活多变的运行时多态来表示程序中复杂多变的符号值。
我们提供了以下几种类型
- `SymExpr`：表示一个符号值的抽象基类，所有符号值类型都继承自这个类。提供了基本的多态类型接口，和一些通用的虚函数如`KindToString`，`toString`等。
- `ConstSymExpr`：继承自`SymExpr`，表示一个常量符号值。它包含一个整数值，并提供了获取该值的接口。
- `VarSymExpr`：继承自`SymExpr`，表示一个变量符号值。它包含一个变量名，并提供了获取该变量名的接口。
- `BinarySymExpr`：继承自`SymExpr`，表示一个二元运算符的符号值。它包含两个子表达式和一个运算符，并提供了获取子表达式和运算符的接口。
- `CompareSymExpr`：继承自`SymExpr`，表示一个比较运算符的符号值。它包含两个子表达式和一个比较运算符，并提供了获取子表达式和比较运算符的接口。
- `RangeSymExpr`：继承自`VarSymExpr`，用来表示一个具有范围约束的变量符号值。它包含一个范围的最小值和最大值，并提供了获取范围的接口。
- `LocSymExpr`：继承自`VarSymExpr`，用来表示一个指针符号值。它包含一个指针的内存区域，并提供了获取内存区域的接口。

本项目的一切符号分析都是基于这个类族进行的。通过这种设计，我们可以在运行时根据实际需要动态地创建和使用不同类型的符号值，从而实现灵活的符号执行分析。
详细代码请见[SymExpr.h](../static/include/SymExpr.h)和[SymExpr.cpp](../static/src/SymExpr.cpp)。

除此之外，我们还提供了`SymExprFactory`类来管理和创建`SymExpr`对象。它提供了一个工厂方法来根据不同的类型创建相应的`SymExpr`对象。
提供了简单的缓存机制与符号化简机制，提高性能减少内存开销。
详细代码请见[SymExprFactory.h](../static/include/SymExprFactory.h)和[SymExprFactory.cpp](../static/src/SymExprFactory.cpp)。

### MemoryRegion
![MemoryRegion](../image/MemoryRegion类图.png)

`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体等。它的设计理念是提供一种灵活的方式来表示和管理程序中的内存区域。
我们提供了以下几种类型
- `MemoryRegion`：表示一个内存区域的抽象基类，所有内存区域类型都继承自这个类。提供了基本的多态类型接口，和一些通用的虚函数如`KindToString`，`toString`等。以及通过函数查找子区域的辅助函数`findSubRegions`。
- `SymbolicRegion`：继承自`MemoryRegion`，用来表示动态分配的内存区域(堆区域)。包含了分配其的指令的指针，和一个标志是否释放的Flag。
- `VarRegion`：继承自`MemoryRegion`，用来表示普通的栈区域。
- `GlobalRegion`：继承自`MemoryRegion`，用来表示全局变量的内存区域。
- `ElementRegion`：继承自`MemoryRegion`，用来表示数组或结构体的子区域，其包含了一个`base`指针指向其父区域，以及一个`offset`表示相对于父区域的偏移量。

详细代码请见[MemoryRegion.h](../static/include/MemoryRegion.h)。

初次之外，我们还提供了`MemoryRegionFactory`类来管理和创建`MemoryRegion`对象。它提供了一个工厂方法来根据不同的类型创建相应的`MemoryRegion`对象。

详细代码请见[MemoryRegionFactory.h](../static/include/MemoryRegionFactory.h)

### ProgramState

![ProgramState](../image/ProgramState类图.png)

`ProgramState`类是符号分析的核心，示程序的状态，它包含了当前程序执行的符号值和内存区域。它的设计理念是提供一种灵活的方式来表示和管理程序的状态。



## Symbolic Execution Layer

## Function Summary Layer

## Error Collection & Report Layer