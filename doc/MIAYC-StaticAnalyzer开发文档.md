# MIAYC Static Analyzer开发文档

## 总体介绍

MIAYC Static Analyzer是MIAYC项目的静态分析部分，为整个项目提供了以下功能：
1. **充当项目的前端**。接收用户输入的代码和配置，进行符号执行静态分析，输出初步分析报告，并将经过特殊标记的IR传递给动态分析部分。
2. **提供符号执行静态分析**。使用LLVM IR进行符号执行静态分析，能够对代码进行深度分析，识别潜在的内存问题。
3. **提供与动态分析部分的接口**。将分析结果传递给动态分析部分，供其进行进一步的内存检测。
4. **提供用户友好的配置选项**。允许用户自定义分析规则和范围，满足不同场景的需求。
5. **提供完整的日志和报告功能**。生成详细的分析日志和报告，帮助用户理解代码中的潜在问题。

项目的主要目标是实现高效、准确的静态分析，并与动态分析部分无缝集成。其整体架构如下图所示：

![静态架构](../image/静态架构.png)

本文档将分别介绍图示五个模块的设计思路，并提供相关的代码实现和使用示例。

## 目录结构

```

```


## IR Module Reader Layer

这一层是静态分析的前端，用于读入用户输入的IR，我们将IR Module组织成Basic Block的CFG(Control Flow Graph)后续的所有分析均基于CFG进行。同时分析得到模块中的CG(Call Graph)用于分析函数调用，分析Dominator Tree以及LoopInfo得到Basic Block的支配关系和循环关系用于针对循环和常见的程序范式执行进一步的优化与分析。

<!-- TODO(qiuy) 这一部分需要等基本开发完后进一步补充 -->

## Program State Analysis Layer

这一层是静态分析的核心模块，我们使用`WorkItem`和`ProgramState`两个核心类来组织和管理程序状态分析。我们将会详细讨论这部分的设计思路和实现细节。

在介绍这两个核心类之前，我们先介绍一下本项目符号执行的基础类：`SymExpr`与`MemoryRegion`。这两个类分别是对程序中抽象符号值的建模和内存的建模。
`SymExpr`类用于表示程序中的符号值，它可以是一个变量、常量或指针。`MemoryRegion`类用于表示程序中的内存区域，它可以是一个变量的内存位置、数组或结构体等。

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