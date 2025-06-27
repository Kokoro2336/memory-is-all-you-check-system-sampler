# MIAYC Dynamic测试文档	

本文档记录了MIAYC Dynamic Analyzer部分的功能测试与性能测试，并与现有静态工具Cppcheck与Clang Static Analyzer进行了对比分析。

## 1. 测试环境

| 环境指标    | 环境参数                         |
| ----------- | -------------------------------- |
| Linux发行版 | Rocky Linux 9.5                  |
| Linux内核   | 5.14.0-503.40.1.el9_5.x86_64     |
| CPU         | Intel Xeon W-2123 (8) @ 3.900GHz |
| 核心数      | 8                                |
| 内存        | 64GB                             |
| LLVM版本    | 21.0.0                           |

## 2. 功能与正确性测试

### 2.1 测试目的

此部分测试旨在验证MIAYC Dynamic Analyzer的功能的正确性，确保其能够正确将代码插入到指定位置且不影响影子内存机制（正确性）并在运行过程中以特定方式（功能）识别和报告各种内存错误。

### 2.2 测试内容与方法

1. 插桩测试

   1. 在开发过程中我们在代码内部添加了许多debug打印信息，这可以清楚地看到编译插桩的过程中调用的函数以及发生的行为，就此可以初步确定插桩函数的正确运行。
   2. 检查生成的ir文件，发现内部包含了我们需要的概率检测的条件判断以及前n次检测的条件判断，还有对于safe型没有做任何处理，对dangerous每次都检测，下面以测试文件GEP.c为例说明

   代码膨胀情况（后面会有在大样本下的平均统计）：

   ```shell
   (os) [bonlow@bonlow ~]$ wc -l original.ll
   938 original.ll
   (os) [bonlow@bonlow ~]$ wc -l instrumented.ll
   2060 instrumented.ll
   ```

   插入前后对比../dynamic/test/ir_diff.diff：

   ```
   (os) [bonlow@bonlow ~]$ clang -S -emit-llvm -O1 -Xclang -disable-llvm-passes -o original.ll GEP.c
   (os) [bonlow@bonlow ~]$ clang -S -emit-llvm -O1 -fsanitize=address -o instrumented.ll GEP.c
   (os) [bonlow@bonlow ~]$ diff -u original.ll instrumented.ll > asan_diff.diff
   ```

   插入ir示例（摘取自asan_diff.diff）（以概率检测为例）：

   ```ir
   %54: 
   %64 = atomicrmw add ptr @__asan_global_counter, i32 1 seq_cst
   %65 = add i32 %64, 1
   %66 = icmp ult i32 %65, 3     ; 概率检测 (1/3)
   %67 = and i1 %63, %66         ; 组合条件
   br i1 %67, label %68, label %74 ; 概率分支
   ```

2. 影子内存检测的正确性（asan核心）：因为修改了asan核心的插桩函数，这里需要使用asan自带的测试用例来检验影子内存机制是否正确，即其是否能够检测出double-free，use-after-return，use-after-free等内存错误。

```shell
(os) [bonlow@bonlow llvm-build]$ ninja check-llvm-instrumentation-addresssanitizer-x86
[0/1] Running lit suite /home/bonlow/llvm/llvm/test/Instrumentation/AddressSanitizer/X86

Testing Time: 2.12s

Total Discovered Tests: 40
  Passed: 4 (100.00%)
(os) [bonlow@bonlow llvm-build]$ ninja check-llvm-instrumentation-hwaddresssanitizer-x86
[0/1] Running lit suite /home/bonlow/llvm/llvm/test/Instrumentation/HWAddressSanitizer/X86

Testing Time: 0.28s

Total Discovered Tests: 8
  Passed: 8 (100.00%)
(os) [bonlow@bonlow llvm-build]$ ninja check-llvm-transforms-inferaddressspaces-x86
[0/1] Running lit suite /home/bonlow/llvm/llvm/test/Transforms/InferAddressSpaces/X86

Testing Time: 0.07s

Total Discovered Tests: 1
  Passed: 1 (100.00%)
```

测试函数举例：

```c
// RUN: %clangxx_asan -O0 -mllvm -asan-instrument-dynamic-allocas %s -o %t
// RUN: not %run %t 2>&1 | FileCheck %s
//
// MSVC doesn't support VLAs
// UNSUPPORTED: msvc

#include <assert.h>
#include <stdint.h>

__attribute__((noinline)) void foo(int index, int len) {
  volatile char str[len] __attribute__((aligned(32)));
  assert(!(reinterpret_cast<uintptr_t>(str) & 31L));
  str[index] = '1'; // BOOM
// CHECK: ERROR: AddressSanitizer: dynamic-stack-buffer-overflow on address [[ADDR:0x[0-9a-f]+]]
// CHECK: WRITE of size 1 at [[ADDR]] thread T0
}

int main(int argc, char **argv) {
  foo(33, 10);
  return 0;
}
```

## 3. 性能与准确性评估

### 3.1 测试目的

为了对分析器进行大规模、标准化的评估，我们使用美国国家标准与技术研究院 (NIST) 的 **Juliet Test Suite for C/C++**。这是一个包含数万个测试用例的大型代码库，覆盖了上百种CWE（Common Weakness Enumeration）漏洞类型。

我们选取了`CWE121_Stack_Based_Buffer_Overflow `,`CWE122_Heap_Based_Buffer_Overflow`, `CWE401_Memory_Leak`，`CWE415_Double_Free`,`CWE416_Use_After_Free`等总计数万个测试用例进行标准化评估。旨在与现有的动态分析工具以及原有的ASan进行全面对比，验证MIAYC Dynamic Analyzer在实际应用中的性能和准确性，量化分析修改对以下方面的影响：

- 运行时性能开销
- 内存占用特性
- 二进制文件大小
- 错误检测能力
- 不同优化级别下的表现

### 3.2 测试方法

测试用例使用juliet-test经过静态处理之后的ir,编写脚本从多个方面测试以及比较。

#### 3.2.1 编译器配置

```python
# 原始Clang编译器路径
BASE_CLANG = "/home/bonlow/llvm-build/bin/clang"

# 修改后的Clang编译器路径
MODIFIED_CLANG = "/home/bonlow/llvm-build/bin/clang"
```

#### 3.2.2 测试参数

```python
# 核心测试参数
TEST_DIR = "juliet-test-ir"  # 包含65,000+ .ll文件
WORKERS = 128               # 并行工作进程数
RUNS_PER_TEST = 5           # 每个测试运行次数
TIMEOUT = 15                # 普通测试超时(秒)
VALGRIND_TIMEOUT = 120      # Valgrind测试超时(秒)

```

#### 3.2.3 测试矩阵

|   配置名称    |     编译器     |        编译选项        |         运行前缀         |   测试目的   |
| :-----------: | :------------: | :--------------------: | :----------------------: | :----------: |
|    direct     |   BASE_CLANG   |          -O2           |            无            |   性能基准   |
| original_asan |   BASE_CLANG   | -O2 -fsanitize=address |            无            | 原始ASan基准 |
| modified_asan | MODIFIED_CLANG | -O2 -fsanitize=address |            无            |  修改后ASan  |
|   valgrind    |   BASE_CLANG   |         -O2 -g         | valgrind --tool=memcheck | Valgrind对比 |

#### 3.2.4 测试流程图

<img src="../image/dynamic-test-flow.png" style="zoom: 33%;" />



#### 3.2.5 配置结构与编译

这里只列出配置结构的而基类，不再赘述

```python
# ===================== 配置结构定义 =====================
@dataclass
class TestConfig:
    """测试配置的基类"""
    name: str  # 配置名称
    timeout: int = TIMEOUT  # 超时时间(秒)
    runs: int = RUNS_PER_TEST  # 运行次数
    compile_flags: List[str] = field(default_factory=list)  # 编译标志
    run_prefix: List[str] = field(default_factory=list)  # 运行前缀命令
```

```python
def compile_ir(ir_path: str, output_exec: str, config: TestConfig, clang_path: str) -> Tuple[bool, str]:
    """编译IR文件"""
    # 使用指定Clang编译器将LLVM IR编译为可执行文件
    # 返回: (编译成功, 错误信息)
```

#### 3.2.6 运行监控

```python
def run_program(exec_path: str, config: TestConfig) -> Dict[str, Optional[float]]:
    """运行程序并返回性能指标"""
    # 运行可执行文件并监控:
    # 1. 执行时间(中位数)
    # 2. 峰值内存占用(RSS)
    # 3. 退出状态码
    # 4. ASan错误报告(如果存在)
```

#### 3.2.7 结果计算

```python
def calculate_metrics(results: List[Dict]) -> None:
    """计算性能指标和开销"""
    # 计算关键性能指标:
    # 原始ASan开销 = (original_asan_time/direct_time - 1)*100
    # 修改ASan开销 = (modified_asan_time/direct_time - 1)*100
    # ASan差异 = (modified_asan_time/original_asan_time - 1)*100
    # 内存膨胀率 = (asan_rss/direct_rss - 1)*100
```

### 3.3 测试结果

