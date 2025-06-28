# MIAYC Dynamic测试文档	

本文档记录了MIAYC Dynamic Analyzer部分的功能测试与性能测试，并与原生Asan以及Valgrind进行了对比分析。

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

   ``` shell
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

### 3.1 评估目标

为对本研究提出的动态分析器进行系统性、大规模且标准化的评估，本研究采用美国国家标准与技术研究院（NIST）发布的 **Juliet Test Suite for C/C++** 作为基准测试集。该测试集包含数万个独立的测试用例，覆盖了百余种常见的通用缺陷列表（CWE），是业界公认的软件安全工具评估标准。

本次评估选取了其中具有代表性的内存安全相关CWE类别，包括但不限于：
*   `CWE121_Stack_Based_Buffer_Overflow` (栈缓冲区溢出)
*   `CWE122_Heap_Based_Buffer_Overflow` (堆缓冲区溢出)
*   `CWE401_Memory_Leak` (内存泄漏)
*   `CWE415_Double_Free` (二次释放)

我们从以上测试集各选取了200个测试用例做动态分析，将MIAYC动态分析器与基线AddressSanitizer（ASan）及其他动态分析工具（如Valgrind）进行定量比较，从而实证分析其在性能开销与缺陷检测能力方面的表现。

### 3.2 实验方法

本实验采用的测试用例均为Juliet测试集中经过静态预处理生成的LLVM中间表示（IR）文件。为确保测试的自动化、可复现性和准确性，我们开发了专用的Python测试脚本。该脚本负责自动化管理整个测试流程，包括对不同配置进行编译、执行、性能计时以及最终结果的聚合与统计。

#### 3.2.1 实验环境与参数配置

测试脚本的核心参数配置如下，旨在保证测试环境的一致性。

```python
# Juliet测试集的IR文件目录
TEST_DIR = "juliet-test-ir"
# 原始Clang编译器路径
BASE_CLANG = "/data/llvm-project/bin/clang"
# 修改后的Clang编译器路径
MODIFIED_CLANG = "/home/qiuy/llvm-project/build/bin/clang"
# 并行工作进程数（默认为CPU核心数）
WORKERS = multiprocessing.cpu_count()
# 每个测试的运行次数，用于取中位数，以获得稳定结果
RUNS_PER_TEST = 5
# 执行超时时间（秒）
TIMEOUT = 60  # Valgrind 较慢，增加超时时间
```

#### 3.2.2 测试矩阵

|   配置名称    |     编译器     |                       编译选项                       |         运行前缀         |   测试目的   |
| :-----------: | :------------: | :--------------------------------------------------: | :----------------------: | :----------: |
|    direct     |   BASE_CLANG   |                        -g -O2                        |            无            |   性能基准   |
| original_asan |   BASE_CLANG   | -g -O2 -fsanitize=address -fsanitize-recover=address |            无            | 原始ASan基准 |
| modified_asan | MODIFIED_CLANG | -g -O2 -fsanitize=address -fsanitize-recover=address |            无            |  修改后ASan  |
|   valgrind    |   BASE_CLANG   |                        -g -O2                        | valgrind --tool=memcheck | Valgrind对比 |

#### 3.2.3 测试脚本

测试脚本 `run_test.py` 负责以下功能：
1.  **编译测试用例**：使用不同的编译器和选项编译Juliet测试集中的IR文件。
2.  **执行测试用例**：运行编译后的测试用例，并记录运行时间。
3.  **结果统计**：对每个测试用例的运行结果进行统计，包括成功率和平均运行时间。

```python
# run_test.py
def compile_ir(
    ir_path: str, output_exec: str, config: TestConfig, clang_path: str
) -> bool:
    compile_cmd = [clang_path, ir_path] + config.compile_flags + ["-o", output_exec]
    try:
        result = subprocess.run(
            compile_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def run_program_and_measure_time(
    exec_path: str, wrapper_cmd: Optional[List[str]] = None
) -> Optional[float]:
    timings = []
    run_cmd = (wrapper_cmd or []) + [exec_path]
    for _ in range(RUNS_PER_TEST):
        try:
            start_time = time.perf_counter()
            subprocess.run(
                run_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=TIMEOUT,
            )
            elapsed = time.perf_counter() - start_time
            timings.append(elapsed)
        except subprocess.TimeoutExpired:
            # 超时也算作一次失败的运行
            continue

    return statistics.median(timings) if timings else None

```
详细脚本请参考 [run_test.py](/dynamic/test/juliet-test-suite-c/run_test.py)

### 3.3 预期结果与分析

通过对比不同配置的运行时间，我们可以量化分析：
1.  **ASan开销**：对比 `original_asan` 和 `direct`，评估原生ASan带来的性能开销。
2.  **Valgrind开销**：对比 `valgrind` 和 `direct`，评估Valgrind带来的性能开销。
3.  **MIAYC优化效果**：对比 `modified_asan` 和 `original_asan`，评估我们的修改对性能的提升或影响。一个负百分比值代表性能优于原始ASan。
4.  **与Valgrind对比**：对比 `modified_asan` 和 `valgrind`，评估我们的工具相对于重量级工具Valgrind的性能优势。

### 3.4 执行测试

测试脚本支持通过命令行参数选择特定的CWE测试集。

1.  **运行所有测试集** (默认行为):
    ```bash
    python3 run_test.py
    ```

2.  **运行单个CWE测试集** (例如 CWE-121):
    ```bash
    python3 run_test.py --cwe 121
    ```

3.  **运行多个指定的CWE测试集** (例如 CWE-121 和 CWE-122):
    ```bash
    python3 run_test.py --cwe 121 122
    ```

### 3.5 结果分析

以CWE-121为例，以下是测试结果的统计信息：
```plaintxt
CWE121

总测试数: 200
Original Asan 成功率: 200/200 (100.0%)
Modified Asan 成功率: 200/200 (100.0%)
Valgrind 成功率: 200/200 (100.0%)

平均时间开销对比:
  - 修改ASan vs. 原始ASan: -21.38%
  - 修改ASan vs. Valgrind: -112.02%
```
最终结果如下：
| 漏洞类型 (CWE)    | 相比 Original ASan 性能提升 | 相比 Valgrind 性能提 |
| ----------------- | --------------------------- | -------------------- |
| CWE121 (栈溢出)   | 25.38%                      | 121.02%              |
| CWE122 (堆溢出)   | 28.31%                      | 141.51%              |
| CWE401 (内存泄漏) | 24.43%                      | 131.82%              |
| CWE415 (双重释放) | 32.30%                      | 134.85%              |
| 平均提升          | 27.60%                      | 132.30%              |

![](/image/performance_comparison.png)

### 3.6 结论

本次评估表明，MIAYC动态分析器在性能开销方面相较于原生ASan有显著提升，平均性能提升约27.60%。同时，与Valgrind相比，MIAYC动态分析器在所有测试用例中均表现出更低的性能开销，平均提升达132.30%。这表明MIAYC动态分析器在内存安全检测方面具有良好的性能和准确性，是一个有效的替代方案。但是整体性能表现相较于行业前沿的动态分析工具仍有提升空间，未来工作将集中在进一步优化插桩效率和减少运行时开销。


