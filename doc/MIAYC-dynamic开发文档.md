# MIRYC Dynamic Analyzer开发文档

## 1. 总体介绍

MIAYC Dynamic Analyzer是MIAYC项目的动态分析部分，为整个项目提供了以下功能：
1. **充当项目的后端**。接收从Static Analyzer传来的带有特殊标记的llvm-IR，依照不同的标记插桩不同的检测代码，在运行时检测堆、栈、全局等内存操作。
2. **支持多种检测策略**。包括概率检测、前n次检测、全量检测等，能够根据静态分析结果灵活调整检测粒度。
3. **与静态分析深度集成**。解析静态分析传递的元数据，针对不同安全级别的指令采用差异化插桩。
4. **高性能与高可扩展性**。通过inline与回调两种插桩方式平衡检测精度与运行时性能，支持多平台和多种内存模型。
5. **完整的日志与报告功能**。运行时生成详细的检测日志和栈回溯，辅助定位和理解内存问题。

Dynamic Analyzer基于Asan修改以对项目进行适配，主要目标是利用静态分析的信息，为不同安全级别的内存指令插入不同的检测代码，实现高效、精准的动态内存错误检测。

Dynamic Analyzer的源码均位于[AddressSanitizer.cpp](../dynamic/src/AddressSanitizer.cpp)和[AddressSanitizerCommon.h](../dynamic/src/AddressSanitizerCommon.h)中。

其整体架构如下图所示：

![动态架构](../image/动态架构.png)

本文档将分别介绍各层模块的设计思路，并提供相关的代码实现和使用示例。

## 2. 工作流程

![1](/image/dynamic_flowchart/整体流程图.png)

大体工作流程如下：

1. 读取静态分析输出的带标记IR，初始化插桩环境。
2. AddressSanitizerPass遍历Module，分发每个Function的插桩任务。
3. Instrumentation Top Layer根据静态元数据和指令类型，选择合适的插桩策略（inline或回调、概率/前n次/全量等）。
4. Inline Instrument Layer/Runtime Callback Layer具体实现检测逻辑。
5. Stack/Global Instrumentation Layer为栈和全局变量插入redzone、poison等保护机制。
6. 运行时收集检测日志，生成报告。

## 3. 目录结构

```bash
> tree -L 2
.
dynamic
├── complile-rt
│   ├── asan_interface_internal.h # 运行时接口定义
│   └── asan_rtl.cpp # 运行时库实现
├── README.md
├── src
│   ├── AddressSanitizerCommon.h # 公共头文件
│   └── AddressSanitizer.cpp # 插桩主流程与核心实现
└── test
    └── juliet-test-suite-c
        └── test.py
```

## 4. IR预处理层（IR Preprocess Layer）

![](/image/dynamic_flowchart/PreprocessLayer.png)

该层是动态分析的前端，负责读取静态分析输出的带有特殊标记的llvm-IR，初始化插桩流程。主要任务包括：
- 检查Module是否具有sanitizer_address标记。
- 遍历Module内所有Function，调用instrumentFunction分发插桩任务。
- 初始化回调、运行时环境、检测参数等。
- 根据内存操作数量选择inline或回调插桩。

### 主要函数
- `AddressSanitizerPass::run`：遍历Module，初始化插桩环境，分发每个Function的插桩任务。
- `instrumentFunction`：遍历函数内所有内存操作，收集并分发插桩任务。

## 5. 插桩顶层（Instrumentation Top Layer）

![](/image/dynamic_flowchart/InstrumentLayer.png)

该层是插桩流程的调度核心，负责根据静态分析和IR传递的信息，决定每条内存操作的插桩策略。

### 设计理念
- **静态-动态协同**：充分利用静态分析传递的元数据（如安全性、检测类型等），实现动静结合的差异化插桩，最大化检测效率与性能。
- **分层调度与解耦**：将插桩决策与底层实现解耦，顶层只负责分发和策略选择，具体检测逻辑由下层实现，便于扩展和维护。
- **灵活策略选择**：支持常规/非常规内存操作、概率/前n次/全量检测等多种策略，适应不同安全需求和性能场景。

### 主要功能与核心流程

#### instrumentMaskedLoadOrStore
- 处理向量化内存访问（如SIMD指令），根据掩码信息对每个有效元素进行检测。
- 典型流程：
  1. 判断指令是否为掩码加载/存储。
  2. 遍历掩码有效位，对每个有效元素调用底层检测逻辑。
  3. 支持不同平台和数据宽度的向量化内存操作。

```cpp
void instrumentMaskedLoadOrStore(Instruction* inst, MaskInfo mask) {
    for (int i = 0; i < mask.size(); ++i) {
        if (mask.isActive(i)) {
            // 针对每个有效元素插桩
            instrumentAddress(inst, i, ...);
        }
    }
}
```

#### doInstrumentAddress
- 负责根据静态元数据的kind字段，选择不同的检测策略。
- 典型流程：
  1. 判断内存操作类型（概率/前n次/全量/危险/安全）。
  2. 常规大小直接分发到对应检测函数。
  3. 非常规大小则分块多次调用底层检测函数。

```cpp
void doInstrumentAddress(Instruction* inst, MetadataInfo meta) {
    if (isUnusualSize(meta)) {
        instrumentUnusualSizeOrAlignment(inst, meta);
        return;
    }
    switch (meta.Kind) {
        case Prob: InstrumentAddressProb(inst, ...); break;
        case Time: InstrumentAddressTime(inst, ...); break;
        case Danger: InstrumentAddress(inst, ...); break;
        default: break;
    }
}
```

#### instrumentUnusualSizeOrAlignment*
- 针对不规则大小或对齐的内存操作，将操作分解为多个常规块，分别插桩。
- 典型流程：
  1. 计算需要分块的数量和每块大小。
  2. 循环调用底层检测函数处理每一块。

```cpp
void instrumentUnusualSizeOrAlignment(Instruction* inst, MetadataInfo meta) {
    int total = meta.size;
    int chunk = getRegularChunkSize();
    for (int offset = 0; offset < total; offset += chunk) {
        InstrumentAddress(inst, offset, chunk, ...);
    }
}
```

#### InstrumentAddressProb/Time/Danger
- 分别实现概率检测、前n次检测、全量检测。
- 典型流程：
  - **概率检测**：生成随机数，按概率决定是否检测。
  - **前n次检测**：维护计数器，仅前n次执行检测。
  - **全量检测**：每次都执行检测。

```cpp
void InstrumentAddressProb(Instruction* inst, ...) {
    if (rand() % N == 0) {
        checkAddress(inst, ...);
    }
}

void InstrumentAddressTime(Instruction* inst, ...) {
    static int count = 0;
    if (count++ < N) {
        checkAddress(inst, ...);
    }
}

void InstrumentAddress(Instruction* inst, ...) {
    checkAddress(inst, ...);
}
```

## 6. Inline插桩层（Inline Instrument Layer）

![](/image/dynamic_flowchart/InlineInstrumentLayer.png)

该层负责在IR中直接插入检测代码，提升检测性能。适用于内存操作数量较少的函数，直接在指令前后插入检测逻辑，避免运行时回调带来的性能损耗。

### 设计理念
- **性能优先**：针对内存操作数量较少的函数，采用inline方式直接在IR中插入检测逻辑，避免函数回调带来的性能损耗。
- **紧耦合检测与指令**：检测代码与原始内存操作紧密绑定，便于编译器优化和错误定位。

### 主要功能与核心流程

#### instrumentMop
- 负责对单条内存操作（如load/store）进行inline插桩。
- 典型流程：
  1. 解析指令类型和操作数。
  2. 计算访问地址和大小。
  3. 调用instrumentAddress插入检测逻辑。

```cpp
void instrumentMop(Instruction* inst) {
    Address addr = getAddress(inst);
    Size sz = getSize(inst);
    instrumentAddress(inst, addr, sz);
}
```

#### instrumentAddress
- 插入具体的检测逻辑，包括shadow memory计算、越界检测等。
- 典型流程：
  1. 计算shadow memory地址。
  2. 生成检测条件（如是否越界）。
  3. 插入检测代码或报错分支。

```cpp
void instrumentAddress(Instruction* inst, Address addr, Size sz) {
    Address shadow = memToShadow(addr);
    if (!isValid(shadow, sz)) {
        generateCrashCode(inst, addr);
    }
}
```

#### instrumentProbabilisticCheck / instrumentAddressProb / instrumentAddressTime
- 实现概率检测、前n次检测等inline检测逻辑。
- 典型流程：
  - 概率检测：插入随机数判断。
  - 前n次检测：插入计数器判断。

```cpp
void instrumentAddressProb(Instruction* inst, ...) {
    if (rand() % N == 0) {
        instrumentAddress(inst, ...);
    }
}

void instrumentAddressTime(Instruction* inst, ...) {
    static int count = 0;
    if (count++ < N) {
        instrumentAddress(inst, ...);
    }
}
```

---

## 7. 栈/全局变量插桩层（Stack/Global Instrumentation Layer）

![](/image/dynamic_flowchart/GlobalnstrumentLayer.png)

该层负责对栈变量和全局变量的插桩与元数据管理。通过在变量周围插入redzone、poison等机制，实现对栈/全局溢出、越界的检测。

### 设计理念
- **全生命周期保护**：对栈和全局变量插入redzone、poison等机制，防止越界和悬挂指针。
- **平台兼容性**：支持多平台（ELF/COFF/MachO）下的全局变量插桩。

### 主要功能与核心流程

#### GlobalIsLinkerInitialized / shouldInstrumentGlobal
- 判断全局变量是否需要插桩。
- 典型流程：
  1. 检查变量属性和链接类型。
  2. 跳过无需插桩的全局变量。

```cpp
bool shouldInstrumentGlobal(GlobalVariable* G) {
    return !G->isConstant() && !G->hasSection(".noasan");
}
```

#### poisonOneInitializer / createInitializerPoisonCalls
- 为全局变量插入redzone和poison初始化。
- 典型流程：
  1. 在变量前后插入redzone。
  2. 在初始化函数中插入poison调用。

```cpp
void poisonOneInitializer(GlobalVariable* G) {
    insertRedzone(G);
    insertPoisonCall(G);
}
```

#### instrumentGlobalsELF/COFF/MachO
- 针对不同平台插桩全局变量。
- 典型流程：
  1. 检查目标平台类型。
  2. 选择合适的插桩实现。

```cpp
void instrumentGlobals(Module& M) {
    if (isELF(M)) instrumentGlobalsELF(M);
    else if (isCOFF(M)) instrumentGlobalsCOFF(M);
    else if (isMachO(M)) instrumentGlobalsMachO(M);
}
```

#### isInterestingAlloca
- 判断栈变量是否需要插桩。
- 典型流程：
  1. 检查变量类型、大小和对齐。
  2. 跳过无需插桩的栈变量。

```cpp
bool isInterestingAlloca(AllocaInst* AI) {
    return AI->getAllocatedType()->isSized() && AI->getAlignment() >= 8;
}
```

---

## 8. 运行时回调/Callback层（Runtime Call/Callback Layer）

![](/image/dynamic_flowchart/RuntimeCallLayer.png)

该层负责将检测逻辑转化为运行时库函数调用，减少IR膨胀。适用于内存操作数量较多的函数，采用回调方式插桩，调用动态库中的检测函数。

### 设计理念
- **IR精简**：通过回调方式将检测逻辑转化为运行时库函数调用，减少IR膨胀。
- **高频场景适配**：适用于内存操作数量较多、inline插桩不现实的函数。

### 主要功能与核心流程

#### generateCrashCode
- 生成检测失败时的崩溃处理代码。
- 典型流程：
  1. 构造错误报告信息。
  2. 调用运行时崩溃接口。

```cpp
void generateCrashCode(Instruction* inst, Address addr) {
    reportError(inst, addr);
    callAsanCrash();
}
```

#### RuntimeCallInserter相关方法
- 插入运行时检测回调。
- 典型流程：
  1. 生成回调参数。
  2. 插入回调函数调用。

```cpp
void insertRuntimeCallback(Instruction* inst, ...) {
    callAsanCheck(inst, ...);
}
```

#### instrumentMemIntrinsic
- 对memcpy/memset等内存操作插入回调。
- 典型流程：
  1. 检查是否为内存相关内建函数。
  2. 替换为带检测的回调实现。

```cpp
void instrumentMemIntrinsic(MemIntrinsic* MI) {
    callAsanMemCheck(MI->getDest(), MI->getLength());
}
```

---

## 9. 配置和优化层（Config & Optimization Layer）

![](/image/dynamic_flowchart/ConfigLayer.png)

该层负责插桩参数、检测粒度、性能优化等配置。通过命令行参数和内部策略，灵活调整插桩行为。
- 支持多平台shadow memory映射、检测粒度、回调阈值等参数配置。
- 提供多种优化选项（如跳过安全指令、全局/栈变量优化、回调优化等）。

### 设计理念
- **灵活可调**：通过命令行参数和内部策略灵活调整插桩行为、检测粒度和性能优化。
- **多平台支持**：支持不同平台下的shadow memory映射和参数配置。

### 主要功能与核心流程

#### getShadowMapping / memToShadow
- 计算shadow memory映射关系。
- 典型流程：
  1. 根据平台和地址空间参数计算映射公式。

```cpp
Address memToShadow(Address addr) {
    return (addr >> kShadowScale) + kShadowOffset;
}
```

#### Cl*系列命令行参数
- 控制插桩行为、检测粒度、优化策略等。
- 典型流程：
  1. 解析命令行参数，设置全局配置。

```cpp
if (ClInstrumentWrites) enableWriteCheck();
if (ClOptGlobals) skipScalarGlobals();
```

#### ClOpt/ClOptStack/ClOptGlobals等
- 控制是否对栈/全局变量进行优化。
- 典型流程：
  1. 根据配置跳过部分插桩或调整检测粒度。

```cpp
if (ClOptStack) skipScalarStackVars();
```

---

## 10. 完成项与不足

### 10.1 完成项

- [X] **分层的模块化架构**：成功将系统划分为IR预处理、插桩顶层、inline插桩、栈/全局插桩、运行时回调、配置优化等层次，各层职责清晰，耦合度低。
- [X] **灵活的插桩策略**：支持概率检测、前n次检测、全量检测等多种插桩方式，能够根据静态分析结果灵活调整检测粒度。
- [X] **高性能的检测实现**：通过inline与回调两种插桩方式平衡检测精度与运行时性能，支持多平台和多种内存模型。
- [X] **完善的栈/全局变量保护**：为栈和全局变量插入redzone、poison等保护机制，有效检测溢出和越界。
- [X] **与静态分析深度集成**：能够解析静态分析传递的元数据，实现动静结合的差异化插桩。
- [X] **丰富的配置与优化选项**：支持多种命令行参数和内部策略，灵活调整插桩行为和检测粒度。
- [X] **完整的日志与报告功能**：运行时生成详细的检测日志和栈回溯，辅助定位和理解内存问题。

### 10.2 不足与展望

- [ ] **路径覆盖与性能权衡**：在大规模程序中，如何平衡检测覆盖率与运行时性能仍是挑战。未来可探索更智能的插桩策略和动态采样机制。
- [ ] **平台适配与兼容性**：当前主要针对x86_64和Linux平台，后续需完善对更多平台（如ARM、Windows等）的支持。
- [ ] **外部库与系统调用建模**：对部分外部库和系统调用的检测能力有限，需持续扩展运行时模型库。
- [ ] **与静态分析的协同优化**：可进一步加强与静态分析的协同，提升整体检测精度与效率。

---