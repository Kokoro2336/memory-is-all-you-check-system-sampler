# MIRYC Dynamic Analyzer开发文档

## 总体介绍

MIAYC Dynamic Analyzer是MIAYC项目的静态分析部分，为整个项目提供了以下功能：

1. **充当项目的后端**：接受从Static Analyzer传来的有特殊标记的llvm-IR，依照不同的标记插桩不同的检测代码，在运行时检测堆内存。
2. **提供概率检测**：在内存操作时有概率地执行检测代码。
3. **提供前n次检测**：该内存操作只会在前n次时运行检测代码，确定安全后不再检测。
4. **与静态良好集成**：解析静态分析数据， 包括指令的安全类型以及概率检测和前n次检测的密度
5. **提供完整的日志和报告功能**：生成详细的分析日志和栈回溯，帮助用户理解代码中的问题。

项目的主要目标是利用静态分析的信息，为不同安全级别的内存指令插入不同的代码，执行不同程度的检测，实现在尽可能检测所有错误的同时保有最好的运行时性能。其整体架构如下图所示：

![](/home/bonlow/Pictures/image.png)

## 目录结构

### IR Preprocess Layer

这一层是与静态前端的接口，接收静态传来的带有特殊标记和信息的llvm-IR，AddressSanitizerPass检查Module是否具有sanitizer_address标记，遍历Module内部的每一个Function并对其调用instrumentFunction，这样会对整个插桩过程中用到的CallBacks函数，RuntimeCallInserter等做初始化，并且会统计总共的内存操作，当内存操作数量小于某阈值时启用inline instrumentation（UseCalls=false,此模式直接插入检测代码，性能好但是会导致ir臃肿），反之则启用Runtime CallBacks Instrumentation（UseCalls=true，此模式会调用动态库函数，性能差，但是代码精简）。

### Instrumentation Top Layer

这是插桩代码的顶层模块，会分析InsterestingMemoryOperands中传入的参数，对其启用不同的优化路径，我们目前不考虑Asan内部带有的ClOpt和ClOptStack优化，只考虑最常用的情况。在此处主要会解析两个重要的标记：

1. 当Operands.Metadata.Kind==Safe时，表明静态分析已经确定该指令安全，所以直接返回，跳过所有插桩。
2. 当Operands.MaybeMask==true时，表明该内存操作是向量化内存加载/存储，此时调用为向量化内存访问提供细颗粒度检测的instrumentMaskedLoadOrStore，反之调用doInstrumentAddress

### `doInstrumentAddress`

通过Operands.kind和是否是非常见大小类型，选择不同的底层插桩函数：

1. 对于常见大小的内存操作，根据kind信息选择：
   1. `Kind == Prob` -> `InstrumentAddressProb`（有1/n概率检测）
   2. `Kind==Time` -> `InstrumentAddressTime`（检测前n次）
   3. `Kind==Danger` -> `InstrumentAddress`（每次都检测）
2. 对于非常见大小的内存操作，我们需要对其分块多次调用插桩函数，对此我们对每种kind实现了相应的`instrumentUnusualSizeOrAlignment##Kind`函数，该函数底层仍然调用对应的`InstrumentAddress##Kind`函数

### `instrumentMaskedLoadOrStore`

## Inline Instrument Layer

