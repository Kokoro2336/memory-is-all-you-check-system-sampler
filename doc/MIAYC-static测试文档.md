# Static Analyzer 测试文档

本文档记录了MIAYC Static Analyzer部分的功能测试与性能测试，并与现有静态工具Cppcheck与Clang Static Analyzer进行了对比分析。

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

此部分测试旨在验证MIAYC Static Analyzer的功能的正确性，确保其能够正确识别和报告各种内存错误。
同时与现有的Cppcheck和Clang Static Analyzer进行对比，验证其准确性和误报率。

### 2.2 测试内容

测试用例位于 `static/irtest/` 目录下，由.c文件和对应的.ll文件组成，主要覆盖以下几种内存安全漏洞：

*   **[`DoubleFree.c`](../static/irtest/DoubleFree.c)**: 包含多种二次释放（Double Free）的场景。
*   **[`HeapOverFlow.c`](../static/irtest/HeapOverFlow.c)**: 包含多种堆缓冲区溢出（Heap Overflow）的场景。
*   **[`UseAfterFree.c`](../static/irtest/UseAfterFree.c)**: 包含多种释放后使用（Use After Free）的场景。
*   **[`MemoryLeak.c`](../static/irtest/MemoryLeak.c)**: 包含多种内存泄漏（Memory Leak）的场景。


现以[`DoubleFree.c`](../static/irtest/DoubleFree.c)为例，展示测试用例的结构：

```c
// DoubleFree.c
#include <stdio.h>
#include <stdlib.h>

...

// DF-16: Double free via a conditionally selected function pointer from an array.
// This tests path sensitivity combined with indirect call resolution.
void do_nothing(void* p) { /* Does nothing */ }
void do_free2(void* p) {
    free(p);
}

void df_conditional_function_pointer(int condition) {
    int* p = (int*)malloc(sizeof(int));
    if (!p)
        return;

    free_func_t func_array[2];
    func_array[0] = do_free2;
    func_array[1] = do_nothing;
    // Based on the condition, we might free the pointer here.
    free_func_t selected_func =
        (condition > 10) ? func_array[1] : func_array[0];
    selected_func(p);

    // If condition > 10, the pointer was already freed.
    // ERROR: Double Free. This is the second free on that specific path.
    free(p);
}

// DF-18: Double free via a generic container with a destructor callback.
void do_free3(void* p) {
    free(p);
}
typedef struct {
    void* data;
} Element;
typedef struct {
    Element* elements;
    int count;
} Container1;
void container_destroy(Container1* c, free_func_t free_cb) {
    for (int i = 0; i < c->count; ++i) {
        if (c->elements[i].data) {
            free_cb(c->elements[i].data);
        }
    }
    free(c->elements);
    free(c);
}
void df_generic_container_callback() {
    int* shared_data = (int*)malloc(sizeof(int));
    if (!shared_data)
        return;

    Container1* c = (Container1*)malloc(sizeof(Container1));
    if (!c) {
        free(shared_data);
        return;
    }
    c->elements = (Element*)malloc(2 * sizeof(Element));
    if (!c->elements) {
        free(shared_data);
        free(c);
        return;
    }

    // Two elements in the container point to the SAME data.
    c->elements[0].data = shared_data;
    c->elements[1].data = shared_data;
    c->count = 2;

    // The generic destructor doesn't know about the aliasing and will call free() twice on the same pointer.
    // ERROR: Double Free. The callback `do_free` will be called twice on `shared_data`.
    container_destroy(c, do_free3);
}
...
// NEG-6: Pointer value is "laundered" through a function return.
// This tests for false positives where an analyzer might confuse two different
// pointers because they are associated with the same variable 'p'.
int* g_sentinel = NULL;

int* _df_free_and_return_sentinel(int* ptr) {
    if (ptr) {
        free(ptr);
    }
    // Return a different, valid pointer.
    return g_sentinel;
}

void df_correct_laundering_through_return() {
    g_sentinel = (int*)malloc(sizeof(int));  // A valid global object.
    if (!g_sentinel)
        return;

    int* p = (int*)malloc(sizeof(int));
    if (!p) {
        free(g_sentinel);
        return;
    }

    // p is freed inside the function, and the variable 'p' now holds the address of g_sentinel.
    p = _df_free_and_return_sentinel(p);

    // CORRECT: This is a valid free of the g_sentinel pointer, NOT a double free of the original p.
    // An analyzer must correctly track the return value assignment.
    free(p);
}

int main(int argc, char* argv[]) {
    printf("Running comprehensive Double Free test suite...\n");

    // Positive cases
    ...
    df_conditional_function_pointer(
        argc);  // Use argc to make the path non-deterministic
    df_realloc_misuse();
    df_generic_container_callback();
    ...
    // Negative cases
    ...
    df_correct_laundering_through_return();
    df_correct_realloc_fail_handling();

    printf("Test suite finished.\n");
    return 0;
}

```

每个测试文件都包含：
*   **正例 (Positive Cases)**: 明确包含漏洞的代码路径，其上方有 `// ERROR: ...` 注释，分析器**应该**报告这些错误。
*   **反例 (Negative Cases)**: 编写正确、安全的代码，分析器**不应该**报告任何错误，用于检测误报（False Positives）。
*   **注释 (Comments)**: 每个测试用例都包含详细的注释，解释代码的意图和预期行为。
*   **Main函数**: 用于为符号执行提供入口点，确保所有测试用例都能被执行。

在每个测试用例的注释中都有注释说明，在此不详细叙述

### 2.3 测试方法

对于每个测试用例，我们均测试了以下三种静态分析工具的输出结果：
*   **MIAYC Static Analyzer**: 使用编译好的`miayc`命令行工具进行分析。使用-r选项在控制台输出测试报告，默认从main函数分析，使用预编译的默认配置。

首先使用`clang`把.c文件编译成LLVM IR文件，然后使用`miayc`进行分析。

```bash
# compile.sh
#/usr/bin/bash
# compile all the .c files to ir files

# if the arg is clean then remove all the .ll files
if [ "$1" == "clean" ]; then
    echo "Cleaning up .ll files..."
    rm -f *.ll
    exit 0
fi
for file in *.c; do
    if [ -f "$file" ]; then
        echo "Compiling $file to IR..."
        clang -S -emit-llvm -g "$file" -o "${file%.c}.ll"
        if [ $? -ne 0 ]; then
            echo "Error compiling $file"
            exit 1
        fi
    else
        echo "No .c files found in the current directory."
    fi
done
```

```bash
> ./miayc --help
Static analyzer for LLVM IR files.
Usage:
  miayc [OPTION...] <input_ir_file>

  -h, --help                    Print usage information.
  -t, --toml arg                Path to the TOML configuration file (optional).
  -r, --report [=arg(=::CONSOLE::)]
                                Generate a report. Outputs to the specified file. If no file is 
                                specified after the flag, outputs to the console.
  -m, --metadata arg            Generate metadata and output to the specified file.
  -s, --start arg               Start function name (optional) (default: main)
  -e, --errors arg              Specify which errors to care about.(Options : DoubleFree, 
                                HeapOverflow, UseAfterFree, InvalidFree) 

> ./miayc -r irtest/DoubleFree.ll

Function: df_simple
Total Errors : 1
----------------------------------------
Instruction:   call void @free(ptr noundef %8) #6, !dbg !67 // DoubleFree.c:23
{
        Execution Count: 1
        Errors:
                Double Free: 1 times
}
----------------------------------------
Function: df_in_branch
Total Errors : 1
----------------------------------------
Instruction:   call void @free(ptr noundef %13) #6, !dbg !73 // DoubleFree.c:34
{
        Execution Count: 1
        Errors:
                Double Free: 1 times
}
----------------------------------------
Function: df_in_loop
Total Errors : 1
----------------------------------------
Instruction:   call void @free(ptr noundef %13) #6, !dbg !76 // DoubleFree.c:46
{
        Execution Count: 10
        Errors:
                Double Free: 10 times
}
----------------------------------------
...
Total Functions with Memory errors: 18
Analysis completed successfully.
```
通过比对输出的错误类型以及函数来确定正确率和误报率。

*  **Cppcheck**: 使用Cppcheck工具进行分析，使用`--enable=all`选项启用所有检查，使用`--force`选项强制执行，以及`--inconclusive`选项要求输出不确定的结果。
```bash
> cppcheck --enable=all --force --inconclusive irtest/DoubleFree.c

DoubleFree.c:23:5: error: Memory pointed to by 'x' is freed twice. [doubleFree]
    free(x);
    ^
DoubleFree.c:21:5: note: Memory pointed to by 'x' is freed twice.
    free(x);
    ^
DoubleFree.c:23:5: note: Memory pointed to by 'x' is freed twice.
    free(x);
    ^
DoubleFree.c:34:9: error: Memory pointed to by 'x' is freed twice. [doubleFree]
        free(x);
        ^
DoubleFree.c:31:5: note: Memory pointed to by 'x' is freed twice.
    free(x);
    ^
DoubleFree.c:34:9: note: Memory pointed to by 'x' is freed twice.

```
通过比对输出的错误类型以及行号来确定正确率和误报率。

*   **Clang Static Analyzer**: 使用Clang Static Analyzer进行分析，使用`scan-build`命令来运行分析器，并生成HTML报告。
```bash
> scan-build -enable-checker alpha.security,security clang DoubleFree.c

DoubleFree.c:23:5: warning: Attempt to free released memory [unix.Malloc]
   23 |     free(x);
      |     ^~~~~~~
DoubleFree.c:34:9: warning: Attempt to free released memory [unix.Malloc]
   34 |         free(x);
      |         ^~~~~~~
DoubleFree.c:46:9: warning: Attempt to free released memory [unix.Malloc]
   46 |         free(x);
      |         ^~~~~~~
DoubleFree.c:62:5: warning: Use of memory after it is freed [unix.Malloc]
   62 |     _df_helper_free(x);
      |     ^~~~~~~~~~~~~~~~~~
DoubleFree.c:73:5: warning: Attempt to free released memory [unix.Malloc]
   73 |     free(y);
      |     ^~~~~~~
DoubleFree.c:84:5: warning: Attempt to free released memory [unix.Malloc]
   84 |     free(*y);
      |     ^~~~~~~~
DoubleFree.c:98:5: warning: Attempt to free released memory [unix.Malloc]
   98 |     free(p);
      |     ^~~~~~~
DoubleFree.c:110:5: warning: Attempt to free released memory [unix.Malloc]
  110 |     free(y);
      |     ^~~~~~~
DoubleFree.c:125:5: warning: Attempt to free released memory [unix.Malloc]
  125 |     free(n.ptr);
      |     ^~~~~~~~~~~
...
17 warnings generated.
scan-build: Analysis run complete.
scan-build: 17 bugs found.
```
通过比对输出的错误类型以及行号来确定正确率和误报率。

### 2.4 测试结果

| 测试用例         | 工具     | TP/预期错误数 | FP  | 耗时(s) | 最大内存消耗(MB) | 备注                     |
| ---------------- | -------- | ------------- | --- | ------- | ---------------- | ------------------------ |
| `DoubleFree.c`   | MIAYC    | 18/18         | 0/7 | 0.1     | 41.75            | 无误报                   |
|                  | Cppcheck | 4/18          | 0/7 | 0.03    | 9.5              | 检测精度较差，但性能极高 |
|                  | CSA      | 17/18         | 0/7 | 0.54    | 83.26            | 检测精度较高，但性能较差 |
| `UseAfterFree.c` | MIAYC    | 14/14         | 0/3 | 0.07    | 41.46            |                          |
|                  | CppCheck | 3/14          | 0/3 | 0.02    | 9.37             |                          |
|                  | CSA      | 13/14         | 0/3 | 0.27    | 74.75            |                          |
| `HeapOverFlow.c` | MIAYC    | 13/13         | 0/6 | 0.09    | 41.86            |                          |
|                  | Cppcheck | 1/13          | 0/6 | 0.03    | 9.12             |                          |
|                  | CSA      | 10/13         | 1/6 | 0.25    | 77.01            |                          |
| `MemoryLeak.c`   | MIAYC    | 13/13         | 0/6 | 0.06    | 41.75            |                          |
|                  | Cppcheck | 5/13          | 0/6 | 0.02    | 9.25             |                          |
|                  | CSA      | 8/13          | 1/6 | 0.56    | 92.13            |                          |

所有输出文件均位于`static/irtest/reports/`目录下。时间与内存均使用`/usr/bin/time -v`命令进行测量。

### 2.5 分析与讨论


| 工具                  | 精确率 (Precision) | 召回率 (Recall) | F1-Score | 总耗时 (s) | 最大内存 (MB) |
| --------------------- | ------------------ | --------------- | -------- | ---------- | ------------- |
| MIAYC (自研)          | 100%               | 100%            | 1.000    | 0.32       | 41.86         |
| Cppcheck              | 100%               | 22.4%           | 0.366    | 0.10       | 9.50          |
| Clang Static Analyzer | 96.0%              | 82.8%           | 0.889    | 1.62       | 92.13         |

* 精确率 (Precision) = TP / (TP + FP)
* 召回率 (Recall) = TP / (TP + FN)
* F1-Score = 2 * (Precision * Recall) / (Precision + Recall)

下面是各个测试的性能对比图：
* DoubleFree.c:
![](../image/basic_test_result/DoubleFree_detailed_comparison.png)
* HeapOverFlow.c:
![](../image/basic_test_result/HeapOverFlow_detailed_comparison.png)
* MemoryLeak.c:
![](../image/basic_test_result/MemoryLeak_detailed_comparison.png)
* UseAfterFree.c:
![](../image/basic_test_result/UseAfterFree_detailed_comparison.png)

最后是总的性能对照图：
![](../image/basic_test_result/summary_performance_comparison.png)

从上表可以清晰地看出：

- MIAYC 在我们自建的irtest测试集上表现完美，F1-Score达到1.0，意味着它不仅没有漏报任何一个我们设计的漏洞（召回率100%），也没有对任何一个安全的反例产生误报（精确率100%）。
- Clang Static Analyzer (CSA) 表现非常出色，F1-Score接近0.89，展现了强大的检测能力，但存在少量漏报和误报，且性能开销最大。
- Cppcheck 虽然运行速度极快且没有误报，但其召回率非常低（仅22.4%），漏掉了大量的复杂漏洞场景，表明其检测深度有限。

## 3. 性能与准确性评估(Juliet Test Suite)

### 3.1 测试目的

为了对分析器进行大规模、标准化的评估，我们使用美国国家标准与技术研究院 (NIST) 的 **Juliet Test Suite for C/C++**。这是一个包含数万个测试用例的大型代码库，覆盖了上百种CWE（Common Weakness Enumeration）漏洞类型。

我们选取了`CWE121_Stack_Based_Buffer_Overflow `,`CWE122_Heap_Based_Buffer_Overflow`, `CWE401_Memory_Leak`，`CWE415_Double_Free`,`CWE416_Use_After_Free`等总计数万个测试用例进行标准化评估。旨在与现有的静态分析工具进行全面对比，验证MIAYC Static Analyzer在实际应用中的性能和准确性。

### 3.2 测试方法

由于Juliet Test Suite的代码量巨大，并且测试脚本无法直接运行，我们采取以下步骤进行测试：

1. **下载Juliet Test Suite**: 从juliet-test-suite的GitHub仓库下载最新版本。
    ```base
    git clone https://github.com/arichardson/juliet-test-suite-c.git
    ```
2. **修改编译脚本与Cmakelist.txt**: 为了进行静态工具的测试，我们需要修改原有的编译脚本和CMakeLists.txt文件，以便生成LLVM IR文件并适配MIAYC的分析流程。同时添加对Cppcheck和Clang Static Analyzer的支持。
修改后的脚本和CmakeLists.txt文件支持只分析C语言文件，生成LLVM IR文件，在构建时运行Cppcheck和Clang Static Analyzer，并生成相应的报告文件等功能。
   
   具体修改请参考`static/test/juliet-test/changes/`目录下的文件。以下展示部分修改内容：
```python
# juliet.py
...
def run_csa(path, cwe_name, jobs, memory_only, all_checkers):
    juliet_print(f"Building and analyzing with CSA on {cwe_name}")
    build_dir = os.path.join(path, "build")
    report_dir = os.path.join(root_dir, "reports", "csa", cwe_name)

    if not os.path.exists(build_dir):
        juliet_print(f"Build directory not found for {path}, skipping CSA.")
        return

    csa_command = ["scan-build", "-k", "-o", report_dir]
    
    if all_checkers:
        juliet_print("CSA: Enabling ALL available checkers (including alpha)")
        csa_command.extend(["-enable-checker", "alpha"])
    elif memory_only:
        juliet_print("CSA: Focusing on specific memory safety checkers")
        csa_command.extend([
            "-enable-checker", "unix.Malloc",
            "-enable-checker", "alpha.security.ArrayBoundV2"
        ])
    else:
        juliet_print("CSA: Using default checkers")
    
    csa_command.extend(["make", f"-j{jobs}", "-k"])
    
    proc = subprocess.Popen(csa_command, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = proc.communicate()
    
    juliet_print(f"Clang Static Analyzer finished for {cwe_name}. Reports are in {report_dir}")


def run_cppcheck(path, cwe_name, memory_only):
    juliet_print(f"Running Cppcheck on {cwe_name}")
    report_dir = os.path.join(root_dir, "reports", "cppcheck")
    os.makedirs(report_dir, exist_ok=True)
    report_file = os.path.join(report_dir, f"{cwe_name}.xml")
    support_dir = os.path.join(root_dir, "testcasesupport")

    if memory_only:
        juliet_print("Cppcheck: Focusing on memory checks")
        enabled_checks = "useAfterFree,doubleFree,memleak,arrayIndexOutOfBounds,bufferAccessOutOfBounds,nullPointer,uninitvar"
    else:
        enabled_checks = "all"

    cppcheck_command = [
        "cppcheck",
        f"--enable={enabled_checks}",
        "--xml",
        f"-I{support_dir}",
        "."
    ]
    
    with open(report_file, 'w') as f_out:
        proc = subprocess.Popen(cppcheck_command, cwd=path, stdout=subprocess.PIPE, stderr=f_out)
        proc.communicate()

    juliet_print(f"Cppcheck finished for {cwe_name}. Report is at {report_file}")


def run(CWE, output_dir, timeout):
    run_script = os.path.join(root_dir, output_dir, "juliet-run.sh")
    if os.path.exists(run_script):
        subprocess.Popen([run_script, str(CWE), timeout]).wait()
    else:
        juliet_print(f"juliet-run.sh not found, skipping run for CWE{CWE}")

```

```cmake
# Cmakelist.txt
...
function(add_juliet_test target_name)
    set(options "")
    set(oneValueArgs "DEFINITION")
    set(multiValueArgs "SOURCES")
    
    cmake_parse_arguments(ARGS "${options}" "${oneValueArgs}" "${multiValueArgs}" ${ARGN})

    if(GENERATE_IR_ONLY)
        # --- IR-Only 模式的逻辑 ---
        list(APPEND ARGS_SOURCES "${SUPPORT_DIR}/io.c")
        set(ir_output_dir "${CMAKE_BINARY_DIR}/${CWE_NAME}/ir")
        set(final_ll_file "${ir_output_dir}/${target_name}.ll")
        set(linked_bc_file "${CMAKE_CURRENT_BINARY_DIR}/${target_name}_temp.bc")
        file(MAKE_DIRECTORY ${ir_output_dir})

        get_property(include_dirs DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR} PROPERTY INCLUDE_DIRECTORIES)
        set(include_flags "")
        foreach(dir ${include_dirs})
            list(APPEND include_flags "-I${dir}")
        endforeach()
        set(compile_flags ${CMAKE_C_FLAGS} ${include_flags} -D${ARGS_DEFINITION})
        list(APPEND compile_flags "-DINCLUDEMAIN")

        set(commands "")
        set(bc_files "")
        foreach(source_file ${ARGS_SOURCES})
            get_filename_component(source_name ${source_file} NAME_WE)
            set(bc_file "${CMAKE_CURRENT_BINARY_DIR}/${target_name}_${source_name}.bc")
            list(APPEND bc_files ${bc_file})
            list(APPEND commands COMMAND ${CMAKE_C_COMPILER} ${compile_flags} -c -emit-llvm -o ${bc_file} ${source_file})
        endforeach()
        list(APPEND commands COMMAND ${LLVM_LINK_EXECUTABLE} -o ${linked_bc_file} ${bc_files})
        list(APPEND commands COMMAND ${LLVM_DIS_EXECUTABLE} -o ${final_ll_file} ${linked_bc_file})
        list(APPEND commands COMMAND ${CMAKE_COMMAND} -E rm ${bc_files} ${linked_bc_file})

        add_custom_target(${target_name}_ir ALL ${commands} DEPENDS ${ARGS_SOURCES} COMMENT "Generating LLVM IR for ${target_name}" VERBATIM)
    else()
        # --- 默认模式：生成可执行文件 ---
        add_executable(${target_name} ${ARGS_SOURCES})
        target_link_libraries(${target_name} PRIVATE support)
        set_target_properties(${target_name} PROPERTIES COMPILE_DEFINITIONS ${ARGS_DEFINITION})
        target_compile_definitions(${target_name} PRIVATE INCLUDEMAIN)
    endif()
endfunction()
# --- 函数定义结束 ---

...

foreach(SOURCE_FILE ${SOURCE_FILES})
  get_filename_component(SOURCE_NAME "${SOURCE_FILE}" NAME)
  get_filename_component(SOURCE_DIRECTORY "${SOURCE_FILE}" DIRECTORY)
  string(REGEX MATCH "^CWE[0-9]+_.+__.+_[0-9][0-9]" EXECUTABLE_NAME "${SOURCE_NAME}")

  if(NOT TARGET "${EXECUTABLE_NAME}-good" AND NOT TARGET "${EXECUTABLE_NAME}-good_ir")
    list(FIND SOURCE_FILES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_good1.cpp" CLASS_TEST)
    if(NOT ${CLASS_TEST} EQUAL "-1")
      add_juliet_test("${EXECUTABLE_NAME}-good" SOURCES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_good1.cpp" DEFINITION "OMITBAD")
      add_juliet_test("${EXECUTABLE_NAME}-bad" SOURCES "${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}_bad.cpp" DEFINITION "OMITGOOD")
    else()
      set(EXECUTABLE_SOURCES ${SOURCE_FILES})
      list(FILTER EXECUTABLE_SOURCES INCLUDE REGEX "^${SOURCE_DIRECTORY}/${EXECUTABLE_NAME}")
      add_juliet_test("${EXECUTABLE_NAME}-good" SOURCES ${EXECUTABLE_SOURCES} DEFINITION "OMITBAD")
      add_juliet_test("${EXECUTABLE_NAME}-bad" SOURCES ${EXECUTABLE_SOURCES} DEFINITION "OMITGOOD")
    endif()

    if(NOT GENERATE_IR_ONLY)
        set_target_properties("${EXECUTABLE_NAME}-good" PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/good")
        set_target_properties("${EXECUTABLE_NAME}-bad" PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/bad")
    endif()
  endif()
endforeach()
```


3. **运行测试与分析报告** : 修改后的juliet脚本中已经包含了运行Cppcheck和CSA的逻辑，但是没有收集分析报的能力，同时也只能生成ir文件，无法运行miayc，因此，我们额外编写了三个脚本用来运行测试和分析报告.

```python
# analysis_cpp_check_report.py
... # 具体实现请参考源文件，在此不过多展示

def main():
    parser = argparse.ArgumentParser(
        description="Parses Cppcheck XML reports, validates findings against a baseline, and calculates performance metrics."
    )
    parser.add_argument(
        "xml_files",
        metavar="FILE",
        nargs='*',
        help="Path to one or more Cppcheck XML report files."
    )
    parser.add_argument(
        "testsuite_dir",
        help="Root directory path of the Juliet test cases (e.g., '.../testcases/')."
    )
    parser.add_argument(
        "ir_dir",
        help="Path to the directory containing generated IR files for baseline calculation."
    )
    parser.add_argument(
        "-e", "--errors",
        nargs='+',
        metavar='ID',
        help="One or more error IDs to report. If not provided, defaults to a set of memory-related errors."
    )
    parser.add_argument(
        "--list-errors",
        action="store_true",
        help="List all available error IDs found in the reports and their counts, then exit."
    )
    
    args = parser.parse_args()

    if not args.xml_files:
        parser.error("At least one XML file must be provided.")

    if args.list_errors:
        total_counts = Counter()
        for xml_file in args.xml_files:
            total_counts.update(extract_error_counts(xml_file))
        
        if not total_counts:
            print("No reportable error IDs found in the provided files.")
        else:
            print("List of available error IDs and their counts found in the reports:")
            max_len = max(len(eid) for eid in total_counts.keys()) if total_counts else 0
            for error_id, count in sorted(total_counts.items()):
                print(f"  - {error_id:<{max_len}} : {count} time(s)")
        sys.exit(0)

    if args.errors:
        error_ids_to_check = set(args.errors)
        print(f"Will report specified errors: {', '.join(error_ids_to_check)}", file=sys.stderr)
    else:
        error_ids_to_check = DEFAULT_MEMORY_ERROR_IDS
        print(f"Will report default memory-related errors.", file=sys.stderr)

    validate_cppcheck_reports(args.xml_files, args.testsuite_dir, args.ir_dir, error_ids_to_check)

if __name__ == "__main__":
    main()

```

我们在脚本中添加了对Cppcheck XML报告的解析、错误ID的提取和验证逻辑。脚本会输出每个测试用例的错误统计信息，并与预期结果进行对比，并统计各项参数。详细实现请参考[analysis_cpp_check_report.py](../static/test/juliet-test/analysis_cpp_check_report.py)

```python
# analysis_csa_report.py

def main():
    parser = argparse.ArgumentParser(
        description="Parse a Clang Static Analyzer (CSA) HTML report to evaluate performance for specific bug types."
    )
    parser.add_argument(
        "html_file",
        help="Path to the input CSA index.html report file."
    )
    parser.add_argument(
        "ir_dir",
        help="Path to the directory containing generated IR files, used for calculating the baseline."
    )
    parser.add_argument(
        "--bug-types",
        nargs='+',
        metavar='TYPE',
        required=True,
        help="One or more exact bug type strings to filter for from the report (e.g., 'Out-of-bound array access')."
    )
    args = parser.parse_args()
    validate_csa_report(args.html_file, args.ir_dir, args.bug_types)

if __name__ == "__main__":
    main()

```

我们在脚本中添加了对CSA HTML报告的解析、错误ID的提取和验证逻辑。脚本会输出每个测试用例的错误统计信息，并与预期结果进行对比，并统计各项参数。详细实现请参考[analysis_csa_report.py](../static/test/juliet-test/analysis_csa_report.py)

```python
# analysis_miayc_report.py
def main():
    parser = argparse.ArgumentParser(
        description="Run the miayc analyzer in parallel and evaluate its accuracy. "
        "Any unknown arguments will be passed directly to the miayc executable."
    )
    parser.add_argument(
        "ir_dir",
        help="Root directory containing the LLVM IR (.ll) files.",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=os.cpu_count(),
        help="Number of parallel threads to use. Defaults to the number of CPU cores.",
    )
    parser.add_argument(
        "--rerun-from-report",
        metavar="REPORT_FILE",
        help="Path to a previous report file. If provided, only re-analyzes the FP and FN files from that report.",
    )

    args, miayc_extra_args = parser.parse_known_args()
    print(f"Using {args.jobs} parallel threads for analysis.")

    if not os.path.isdir(args.ir_dir):
        print(f"Error: The provided path '{args.ir_dir}' is not a valid directory.")
        return

    analyze_miayc_output(
        args.ir_dir, miayc_extra_args, args.jobs, args.rerun_from_report
    )


if __name__ == "__main__":
    main()

```

我们在脚本中添加了对MIAYC分析报告的解析、错误ID的提取和验证逻辑。脚本会输出每个测试用例的错误统计信息，并与预期结果进行对比，并统计各项参数。详细实现请参考[analysis_miayc_report.py](../static/test/juliet-test/analysis_miayc_report.py)

4. **运行测试**: 使用修改后的脚本运行测试，并生成报告。我们额外编写了`run_test.py`脚本，来自动化进行测试。整体流程以CWE121为例，运行以下命令：

```bash
mkdir reports/CWE121
# 进入juliet-test-suite-c目录
cd juliet-test-suite-c
# 运行cppcheck
./juliet.py 121 -c
/usr/bin/time -v ./juliet.py 121 -g --only-c-files --run-cppcheck -j 8 2> ../reports/CWE121/cppcheck.output 1>&2

# 运行CSA
./juliet.py 121 -c
/usr/bin/time -v ./juliet.py 121 --only-c-files -g --run-csa --csa-all-checkers -m -j 8 2> ../reports/CWE121/csa.output 1>&2

# 生成编译的base文件
/usr/bin/time -v ./juliet.py 121 --only-c-files -g -j 8 2> ../reports/CWE121/base.output 1>&2
# 生成IR文件
./juliet.py 121 -c
# 生成IR文件不需要重定向到文件中
./juliet.py 121 --only-c-files --ir-only -g -j 8 -m > /dev/null

# 运行miayc
cd ..
# l1
/usr/bin/time -v python3 ./analysis_miayc_report.py -j 8 juliet-test-suite-c/bin/CWE121/ir -e HeapOverflow -l 1 1> reports/CWE121/miayc_analysis_l1.output 2>&1
# l2
/usr/bin/time -v python3 ./analysis_miayc_report.py -j 8 juliet-test-suite-c/bin/CWE121/ir -e HeapOverflow -l 2 1> reports/CWE121/miayc_analysis_l2.output 2>&1
# l3
/usr/bin/time -v python3 ./analysis_miayc_report.py -j 8 juliet-test-suite-c/bin/CWE121/ir -e HeapOverflow -l 3 1> reports/CWE121/miayc_analysis_l3.output 2>&1

# 分析cppcheck & csa的报告
python3 ./analysis_cpp_check_report.py juliet-test-suite-c/reports/cppcheck/CWE121_Stack_Based_Buffer_Overflow.xml juliet-test-suite-c/testcases/CWE121_Stack_Based_Buffer_Overflow juliet-test-suite-c/bin/CWE121/ir -e "arrayIndexOutOfBoundsCond" "bufferAccessOutOfBounds" "arrayIndexOutOfBounds" > reports/CWE121/cppcheck_analysis.output

python3 ./analysis_csa_report.py juliet-test-suite-c/reports/csa/CWE121_Stack_Based_Buffer_Overflow/2025-06-24-193606-2805406-1/index.html juliet-test-suite-c/bin/CWE121/ir --bug-type "insecure memory buffer" "Out-of-bound access" > reports/CWE121/csa_analysis.output
```

```bash
> ./run_test.py --help
usage: run_test.py [-h] [-c] [-j JOBS] [-r] [--miayc-errors MIAYC_ERRORS [MIAYC_ERRORS ...]] [--cppcheck-errors CPPCHECK_ERRORS [CPPCHECK_ERRORS ...]]
                   [--csa-bug-types CSA_BUG_TYPES [CSA_BUG_TYPES ...]] [--skip-generation] [--skip-miayc]
                   cwe

Automates the testing and analysis workflow for MIAYC, Cppcheck, and CSA on the Juliet Test Suite.

positional arguments:
  cwe                   The CWE number to test (e.g., 121).

optional arguments:
  -h, --help            show this help message and exit
  -c, --clean           Clean all generated files for the specified CWE and exit.
  -j JOBS, --jobs JOBS  Number of parallel jobs to use.
  -r, --restart         Clean the Juliet build directory before each generation step.
  --miayc-errors MIAYC_ERRORS [MIAYC_ERRORS ...]
                        The -e arguments to pass to analysis_miayc_report.py (e.g., HeapOverflow).
  --cppcheck-errors CPPCHECK_ERRORS [CPPCHECK_ERRORS ...]
                        The -e arguments to pass to analysis_cpp_check_report.py (e.g., arrayIndexOutOfBounds).
  --csa-bug-types CSA_BUG_TYPES [CSA_BUG_TYPES ...]
                        The --bug-type arguments to pass to analysis_csa_report.py (e.g., 'Out-of-bound access').
  --skip-generation     Skip all file generation steps and proceed directly to analysis.
  --skip-miayc          Skip the MIAYC analysis step.
```
具体脚本请参考[run_test.py](../static/test/juliet-test/run_test.py)

根据不同测试集可能出现的不同错误类型，我们可以通过`--miayc-errors`,`--cppcheck-errors`,`--csa-bug-types`选项指定从各个分析器报告中摘取分析的错误类型。根据具体情况，我们运行了如下命令：

```bash
# CWE121
./run_test.py 121 -r -j 8 --miayc-errors HeapOverflow --cppcheck-errors "arrayIndexOutOfBoundsCond" "bufferAccessOutOfBounds" "arrayIndexOutOfBounds" --csa-bug-types "insecure memory buffer" "Out-of-bound access"
# CWE122
./run_test.py 122 -r -j 8 --miayc-errors HeapOverflow --cppcheck-errors "arrayIndexOutOfBoundsCond" "bufferAccessOutOfBounds" "arrayIndexOutOfBounds" --csa-bug-types "insecure memory buffer" "Out-of-bound access"
# CWE401
./run_test.py 401 -r -j 8 --miayc-errors MemoryLeak --cppcheck-errors "memleak" "memleakOnRealloc" --csa-bug-types "Memory leak"
# CWE415
./run_test.py 415 -r -j 8 --miayc-errors DoubleFree --cppcheck-errors "doubleFree" --csa-bug-typ
es "Double free" "Use-after-free"
# CWE416
./run_test.py 416 -r -j 8 --miayc-errors UseAfterFree --cppcheck-errors "deallocuse" --csa-bug-types "Use-after-free"
```

所有测试结果均位于`static/test/juliet-test/reports/`目录下我们将在下一节详细分析测试报告。

### 3.3 测试结果

本部分将详细分析三个静态分析工具在Juliet Test Suite上的测试结果格式。我们将重点关注每个工具的检测精度、召回率、误报率以及性能表现。

脚本生成的报告结构如下所示：
```bash
> tree
.
├── CWE121
│   ├── cppcheck_analysis.output # Cppcheck结果分析报告
│   ├── cppcheck_generation.log # Cppcheck生成日志
│   ├── csa_analysis.output # CSA结果分析报告
│   ├── csa_generation.log # CSA生成日志
│   ├── miayc_analysis_l1.output # MIAYC L1分析报告
│   ├── miayc_analysis_l2.output # MIAYC L2分析报告
│   └── miayc_analysis_l3.output # MIAYC L3分析报告
├── ...
```
其中Cppcheck和CSA包含一份分析报告(XXX_analysis.output)和一份生成日志(XXX_generation.log)，分别对应对其结果的综合分析和生成过程的日志信息。MIAYC则包含三个不同层级的分析报告，分别对应L1、L2和L3的分析结果。

以CWE122的报告为例：
```bash
# cppcheck_analysis.output
Will report specified errors: arrayIndexOutOfBoundsCond, arrayIndexOutOfBounds, bufferAccessOutOfBounds

Analyzing 1 Cppcheck report(s)...

Counting baseline files from juliet-test-suite-c/bin/CWE122/ir...
Counting complete: Found 3340 total files.

--- Cppcheck Evaluation Report ---
Error IDs Analyzed: arrayIndexOutOfBounds, arrayIndexOutOfBoundsCond, bufferAccessOutOfBounds

Total files analyzed: 3340
  - 'bad' files (should report errors): 1670
  - 'good' files (should not report errors): 1670

--- Confusion Matrix ---
  - True Positives (TP):  399 (Correctly identified 'bad' files)
  - False Positives (FP):   54 (Incorrectly identified 'good' files as 'bad')
  - True Negatives (TN): 1616 (Correctly ignored 'good' files)
  - False Negatives (FN): 1271 (Failed to identify 'bad' files)

--- Performance Metrics ---
  - Accuracy:  60.33%
  - Precision: 88.08%
  - Recall:    23.89%
  - F1-Score:  0.3759
```

报告中明确指出了分析的错误类型，测试用例总数，以及每个工具的检测结果，包括真正例（TP）、假正例（FP）、真负例（TN）和假负例（FN）。同时还计算了准确率、精确率、召回率和F1分数等精确度指标。

```bash
# cppcheck_generation.log
-- The C compiler identification is Clang 21.0.0
-- The CXX compiler identification is Clang 21.0.0
-- Detecting C compiler ABI info
-- Detecting C compiler ABI info - done
-- Check for working C compiler: /usr/local/bin/clang - skipped
-- Detecting C compile features
-- Detecting C compile features - done
-- Detecting CXX compiler ABI info
-- Detecting CXX compiler ABI info - done
-- Check for working CXX compiler: /usr/local/bin/clang++ - skipped
-- Detecting CXX compile features
-- Detecting CXX compile features - done
-- Compiling only C files.
-- Configuring done (6.3s)
-- Generating done (4.3s)
-- Build files have been written to: /home/qiuy/2025OS-proj248/static/test/juliet-test/juliet-test-suite-c/testcases/CWE122_Heap_Based_Buffer_Overflow/build
========== generating /home/qiuy/2025OS-proj248/static/test/juliet-test/juliet-test-suite-c/testcases/CWE122_Heap_Based_Buffer_Overflow ==========
========== Running Cppcheck on CWE122_Heap_Based_Buffer_Overflow ==========
========== Cppcheck finished for CWE122_Heap_Based_Buffer_Overflow. Report is at /home/qiuy/2025OS-proj248/static/test/juliet-test/juliet-test-suite-c/reports/cppcheck/CWE122_Heap_Based_Buffer_Overflow.xml ==========
	Command being timed: "./juliet.py 122 -g --only-c-files --run-cppcheck -j 8"
	User time (seconds): 156.86
	System time (seconds): 27.80
	Percent of CPU this job got: 515%
	Elapsed (wall clock) time (h:mm:ss or m:ss): 0:35.79
	Average shared text size (kbytes): 0
	Average unshared data size (kbytes): 0
	Average stack size (kbytes): 0
	Average total size (kbytes): 0
	Maximum resident set size (kbytes): 139552
	Average resident set size (kbytes): 0
	Major (requiring I/O) page faults: 4
	Minor (reclaiming a frame) page faults: 6565675
	Voluntary context switches: 68010
	Involuntary context switches: 68913
	Swaps: 0
	File system inputs: 128
	File system outputs: 363480
	Socket messages sent: 0
	Socket messages received: 0
	Signals delivered: 0
	Page size (bytes): 4096
	Exit status: 0
```
生成日志则详细记录了编译器信息、CMake配置过程、Cppcheck运行情况以及性能统计信息，包括用户时间、系统时间、CPU使用率等。我们通过分析生成日志来获得每个测试用例的性能数据。

例如：cppcheck在CWE122的生成日志显示过程消耗总时间为35.79s，减去配置和生成的时间（6.3s + 4.3s），实际Cppcheck分析时间为25.16s。

miayc的报告则包含三个层级的分析结果，分别对应L1、L2和L3的分析报告。每个报告中都详细记录了相应层级的检测结果和性能数据，还包含了所有FP,FN的文件列表。在此不再赘述。

### 3.4 结果分析与讨论

我们测试了CWE121、CWE122、CWE401、CWE415和CWE416五个CWE漏洞类型的测试用例，以下是各个工具在Juliet Test Suite上的综合性能与准确性评估结果：

* CWE121
![](../image/metrics_test_result/CWE121_metrics_bar.png)

* CWE122
![](../image/metrics_test_result/CWE122_metrics_bar.png)

* CWE401
![](../image/metrics_test_result/CWE401_metrics_bar.png)

* CWE415
![](../image/metrics_test_result/CWE415_metrics_bar.png)

* CWE416
![](../image/metrics_test_result/CWE416_metrics_bar.png)

从以上结果可以看出：cppcheck虽然在性能表现上极好，但由于其为源代码级分析工具，很难分析复杂的漏洞场景，导致其召回率极低，漏报严重。Clang Static Analyzer在检测精度上表现较好，但性能欠佳，尤其在处理复杂漏洞时耗时较长，并且在CWE416(use-after-free)测试集中表现欠佳。MIAYC Static Analyzer在所有内存问题测试用例中表现极佳，虽然在L1精度模式下召回率略低于CSA，但在L2和L3模式下精度和召回率均超过CSA，且性能表现优异。

### 3.5 错误用例分析

本节中我们将详细分析MIAYC的FP与FN错误用例，详细讨论现在MIAYC的不足之处以及未来的改进方向。

#### FN(False Negative) 错误用例

1. `CWE121_Stack_Based_Buffer_Overflow__CWE135_01-bad.ll`
    ```c
    //  CWE121_Stack_Based_Buffer_Overflow__CWE135_01.c    
    #include "std_testcase.h"

    #include <wchar.h>

    #define WIDE_STRING L"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    #define CHAR_STRING "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"

    #ifndef OMITBAD

    void CWE121_Stack_Based_Buffer_Overflow__CWE135_01_bad()
    {
        void * data;
        data = NULL;
        /* POTENTIAL FLAW: Set data to point to a wide string */
        data = (void *)WIDE_STRING;
        {
            /* POTENTIAL FLAW: treating pointer as a char* when it may point to a wide string */
            size_t dataLen = strlen((char *)data);
            void * dest = (void *)ALLOCA((dataLen+1) * sizeof(wchar_t));
            (void)wcscpy(dest, data);
            printLine((char *)dest);
        }
    }
    ```
    该测试用例是一个典型的栈基缓冲区溢出漏洞。它将一个宽字符字符串错误地处理为普通字符字符串，导致缓冲区溢出。MIAYC没有支持对宽字符串的特殊处理，导致无法正确识别该漏洞。未来可以考虑增加对宽字符字符串的支持，或在分析过程中进行类型推断，以更准确地识别此类问题。
2. `CWE122_Heap_Based_Buffer_Overflow__sizeof_struct_01-bad.ll`
    ```c
    // CWE122_Heap_Based_Buffer_Overflow__sizeof_struct_01.c
    void CWE122_Heap_Based_Buffer_Overflow__sizeof_struct_01_bad()
    {
        twoIntsStruct * data;
        /* Initialize data */
        data = NULL;
        /* INCIDENTAL: CWE-467 (Use of sizeof() on a pointer type) */
        /* FLAW: Using sizeof the pointer and not the data type in malloc() */
        data = (twoIntsStruct *)malloc(sizeof(data));
        if (data == NULL) {exit(-1);}
        data->intOne = 1;
        data->intTwo = 2;
        /* POTENTIAL FLAW: Attempt to use data, which may not have enough memory allocated */
        printStructLine(data);
        free(data);
    }
  
    ```
    该测试用例是一个堆基缓冲区溢出漏洞。它在分配内存时使用了错误的大小计算方式，导致分配的内存不足以容纳结构体。但是本测试用例中Struct的大小在64-bit系统下的大小正好是指针的大小，在基于符号执行与IR的miayc中，由于IR中C语义的消失，无法在符号执行时检测到该漏洞(因为符号执行时只能看到指针的大小为8，而结构体的大小正好也是8，因此无法触发漏洞报告)。未来可以考虑在符号执行时增加对结构体大小的推断，或在IR转换过程中保留更多的类型信息，以便更准确地识别此类问题。
3. `CWE401_Memory_Leak__malloc_realloc_char_01-bad.ll`
    ```c
    void CWE401_Memory_Leak__malloc_realloc_char_01_bad()
    {
        {
            char * data = (char *)malloc(100*sizeof(char));
            if (data == NULL) {exit(-1);}
            /* Initialize and make use of data */
            strcpy(data, "A String");
            printLine(data);
            /* FLAW: If realloc() fails, the initial memory block will not be freed() */
            data = (char *)realloc(data, (130000)*sizeof(char));
            if (data != NULL)
            {
                /* Reinitialize and make use of data */
                strcpy(data, "New String");
                printLine(data);
                free(data);
            }
        }
    }
    ```
    该测试用例是一个内存泄漏的漏洞，其假设在`realloc`失败时，原有的内存块不会被释放。MIAYC在处理`realloc`时默认假设其成功，导致无法报告该漏洞。未来可以考虑在符号执行中增加对`realloc`失败的处理逻辑，或在IR转换过程中保留更多的内存管理信息，以便更准确地识别此类问题。


#### FP(False Positive) 错误用例
1. CWE121_Stack_Based_Buffer_Overflow__CWE129_connect_socket_01-good.ll

    ```c
    // CWE121_Stack_Based_Buffer_Overflow__CWE129_connect_socket_01.c
    ...
    recvResult = recv(connectSocket, inputBuffer, CHAR_ARRAY_SIZE - 1, 0);
    if (recvResult == SOCKET_ERROR || recvResult == 0)
    {
        break;
    }
    /* NUL-terminate the string */
    inputBuffer[recvResult] = '\0';
    ...
    ```
    miayc错误认为`inputBuffer[recvResult] = '\0';`语句可能导致栈基缓冲区溢出，实际上由于`recv`函数的返回值`recvResult`是从网络套接字读取的，且在使用前已经检查了其有效性，因此不会发生缓冲区溢出。未来可以考虑增加对网络函数返回值的特殊处理逻辑，以避免误报此类情况。

2. `CWE121_Stack_Based_Buffer_Overflow__CWE806_char_alloca_loop_08-good.ll`
    ```c
    /* goodG2B1() - use goodsource and badsink by changing the staticReturnsTrue() to staticReturnsFalse() */
    static void goodG2B1()
    {
        char * data;
        char * dataBuffer = (char *)ALLOCA(100*sizeof(char));
        data = dataBuffer;
        if(staticReturnsFalse())
        {
            /* INCIDENTAL: CWE 561 Dead Code, the code below will never run */
            printLine("Benign, fixed string");
        }
        else
        {
            /* FIX: Initialize data as a small buffer that as small or smaller than the small buffer used in the sink */
            memset(data, 'A', 50-1); /* fill with 'A's */
            data[50-1] = '\0'; /* null terminate */
        }
        {
            char dest[50] = "";
            size_t i, dataLen;
            dataLen = strlen(data);
            /* POTENTIAL FLAW: Possible buffer overflow if data is larger than dest */
            for (i = 0; i < dataLen; i++)
            {
                dest[i] = data[i];
            }
            dest[50-1] = '\0'; /* Ensure the destination buffer is null terminated */
            printLine(data);
        }
    }
    ```
    该测试用例是一个栈基缓冲区溢出漏洞的良性用例。MIAYC错误地认为`dest[i] = data[i];`语句可能导致缓冲区溢出，虽然`data`被分配为100个字符的大小，但在`goodG2B1`函数中，`data`被初始化为50个字符的字符串，因此不会发生缓冲区溢出。出现该情况的原因在于miayc在处理`strlen`是采用了保守的估计方式，直接采用了其分配大小作为长度，而没有考虑到实际的初始化内容。未来可以单独添加对字符串的支持来避免此类误报。

## 4. 深层性能评估(C Code Generation)
### 4.1 测试目的

在Juliet测试集验证了MIAYC在真实漏洞场景下的高精度与高召回率之后，为进一步量化其性能特征、定位潜在瓶颈并评估其可扩展性，本节设计并实施了一套系统的、可自动化的深度性能测试方案。

该方案遵循**控制变量法**的核心原则，利用定制的参数化代码生成器（`CGener.py`）产出具有精确可控复杂度特征的C语言基准测试程序。通过系统性地改变单一复杂度维度（如分支嵌套深度、函数数量、指针别名密度），并利用自动化测试框架（`run_test.py`）对MIAYC、Cppcheck及Clang Static Analyzer (CSA)进行基准测试，我们得以独立地观察各因素对分析器性能（CPU时间、内存消耗）的影响，从而揭示其内在的性能模型与可扩展性边界。


### 4.2 性能评估维度

为实现对分析器性能的全面刻画，我们定义了以下三个关键评估维度，并量化其对应的自变量与因变量。

| 评估维度         | 自变量 (Independent Variables)    | 因变量 (Dependent Variables)              |
| :--------------- | :-------------------------------- | :---------------------------------------- |
| **控制流复杂度** | **分支嵌套深度** (`branch_depth`) | **CPU时间 (s)**: 进程消耗的用户态CPU时间  |
| **代码规模**     | **函数数量** (`num_functions`)    | **峰值内存 (MB)**: 进程占用的最大物理内存 |
| **数据流复杂度** | **指针别名数量** (`num_aliases`)  | **吞吐量 (行/s)**: 每秒分析的代码行数     |

### 4.3 测试方法与自动化流程

为确保测试的科学性、可重复性与高效性，我们构建了一套由代码生成、测试执行、性能度量和结果聚合组成的闭环自动化测试流程。


#### 4.3.1 基准程序生成 (`CGener.py`)

`CGener.py`是一个参数化的C代码生成器，其核心职责是根据输入的复杂度指标，动态创建符合要求的C语言源文件。

*   **设计思路**：脚本基于`CCodeGenerator`类实现，通过接收命令行参数（如`--num-functions`, `--branch-depth`）进行模块化代码生成。这种设计允许独立或组合地构造仅在单一维度上存在差异的测试用例。
*   **功能特性**：
    *   **控制流生成**：生成具有指定嵌套深度的`if-else`结构，用以模拟路径爆炸（Path Explosion）场景。
    *   **数据流生成**：在代码中注入指定数量的指针别名，用以评估分析器内存模型的处理能力。
    *   **规模生成**：通过控制函数数量与函数内工作负载，测试分析器的过程间分析效率与大规模代码的扩展性。
    *   **抑制编译器优化**：利用`rand()`等运行时值初始化关键变量，确保生成的逻辑分支在编译期无法被消除，从而对静态分析器的符号执行引擎构成有效挑战。

* **示例代码**
    ```python
    def _generate_workload_unit(self, indent):
            """
            生成一个工作单元，可能包含算术、数组、内存或指针别名操作。
            """
            # 增加指针别名在工作负载中的出现概率
            choices = ['arithmetic', 'array', 'memory', 'alias', 'alias']
            workload_type = random.choice(choices)

            if workload_type == 'arithmetic':
                var = self._get_unique_var()
                op = random.choice(['+', '-', '*', '/'])
                val1 = f"(rand() % 100)"
                val2 = random.randint(1, 10) if op == '/' else random.randint(1, 100)
                self._add_line(f"int {var} = {val1} {op} {val2};", indent)
                self._add_line(f"{self.global_sink_var} += {var};", indent)

            elif workload_type == 'array':
                arr_name = self._get_unique_var("arr")
                index = random.randint(0, 9)
                self._add_line(f"int {arr_name}[10];", indent)
                self._add_line(f"{arr_name}[{index}] = rand();", indent)
                self._add_line(f"{self.global_sink_var} += {arr_name}[{index}];", indent)

            elif workload_type == 'memory':
                ptr_name = self._get_unique_var("ptr")
                self._add_line(f"char* {ptr_name} = (char*)malloc(16);", indent)
                self._add_line(f"if ({ptr_name} != NULL) {{", indent)
                self._add_line(f"strcpy({ptr_name}, \"hello\");", indent + 1)
                self._add_line(f"free({ptr_name});", indent + 1)
                self._add_line("}", indent)
        
            elif workload_type == 'alias':
                num_aliases = self.config.get("num_aliases", 3) # 在函数中生成较少的别名
                if num_aliases > 0:
                    self.generate_pointer_aliases(indent, num_aliases)

    ```
    该代码片段展示了如何生成一个测试用的C代码片段。它随机选择生成算术运算、数组操作、内存分配或指针别名等工作负载单元，并将其添加到代码中。通过这种方式，我们可以灵活地控制生成代码的复杂度和特征。

* **示例结果**

    执行以下指令以获得一个实例生成文件：
    ```bash
    > python CGener.py -o benchmark_default.c --num-functions 1 --workload-per-func 2 --branch-depth 1 --num-aliases 2
    ```
    生成的`benchmark_default.c`文件内容如下：
    ```c
    #include <stdio.h>
    #include <stdlib.h>
    #include <string.h>

    int g_sink = 0; // 全局变量，用于消耗局部变量避免警告

    void func0_0() {
        int var_1 = (rand() % 100) / 6;
        g_sink += var_1;
        int var_2 = (rand() % 100) - 28;
        g_sink += var_2;
    }

    int main(int argc, char* argv[]) {
        srand(argc); // 使用运行时值初始化随机种子
        // --- 顶层控制流复杂度测试 ---
        int var_3 = rand();
        if (var_3 % 2 == 0) {
            int target_4 = rand() % 50;
            int *p0_5 = &target_4;
            int *p1_6 = &target_4;
            (*p0_5) += 4;
            (*p1_6) += 3;
            g_sink += *p1_6;
        } else {
            char* ptr_7 = (char*)malloc(16);
            if (ptr_7 != NULL) {
                strcpy(ptr_7, "hello");
                free(ptr_7);
            }
        }
        // --- 结束控制流复杂度测试 ---

        // --- 调用包含数据流复杂度的函数 ---
        func0_0();
        // --- 结束函数调用 ---

        printf("Benchmark finished. Sink value: %d\n", g_sink);
        return 0;
    }
    ```
#### 4.3.2 自动化测试执行 (`run_test.py`)

`run_test.py`是自动化测试流程的核心调度器，负责编排从代码生成到结果分析的完整工作流。

*   **工作流程**：
    1.  **参数解析与任务分发**：脚本解析用户指定的测试维度（如`--dimension branch-depth`）、测试范围及步长，并利用多进程模型并行执行测试任务。
    2.  **迭代测试循环**：在每次迭代中，脚本：
        a. **调用`CGener.py`**：传入当前迭代的参数，生成一个临时的C源文件。
        b. **执行分析**：依次调用MIAYC、Cppcheck和CSA对生成的源文件进行分析。
        c. **性能度量**：每个分析命令均通过系统工具`/usr/bin/time -v`进行度量，精确捕获其**用户态CPU时间**和**峰值常驻内存**。
        d. **结果聚合**：解析`time`命令的输出，将性能数据与该次运行的所有控制变量（如`branch_depth`, `num_aliases`等）一同记录到指定的CSV文件中。
    3.  **自动清理**：测试任务完成后，自动清理所有临时文件与目录。


*   **使用方法**：
    通过命令行可以灵活地启动不同维度的测试。以下为本次评估中使用的核心命令示例：

    *   **测试分支深度**:
        ```bash
        ./run_test.py  --branch-depth-range 1 8 1 --workers 6 -o reports/branch1_8.csv
        ```
        此命令将测试分支深度从1到8（步长为1）的变化。脚本会自动生成相应的C代码，并对其进行分析。

    *   **测试函数数量**:
        ```bash
        ./run_test.py --num-functions-range 100 400 10 --branch-depth-range 1 2 1 --workers 6 -o reports/function100_400.csv
        ```
        此命令将测试函数数量从100到400（步长为10），并且分支深度为1或2。脚本会生成相应的C代码并进行分析。

    *   **测试指针别名数量**:
        ```bash
        ./run_test.py --num-aliases-range 1 20 1 --branch-depth-range 1 2 1 --workers 6 -o reports/alias1_20.csv
        ```
        此命令将测试指针别名数量从1到20（步长为1），并且分支深度为1或2。脚本会生成相应的C代码并进行分析。

### 4.4 数据收集分析

本节将对收集到的性能数据进行可视化呈现与深入分析。

#### 4.4.1 分支深度测试结果


![](../image/static_performance_plot/分支深度影响_performance.png)
![](../image/static_performance_plot/分支深度影响_throughput.png)

**分析**：实验结果表明，控制流复杂度是影响MIAYC性能的关键因素。如图所示，MIAYC的CPU时间与内存消耗随着分支深度的增加呈现**指数级增长**，导致其吞吐量急剧下降。MIAYC在面对分支嵌套时，需要探索的路径空间（状态空间）发生组合爆炸。相比之下，CSA的性能表现出极高的稳定性，几乎不受分支深度的影响，这可能得益于其高效的路径剪枝、状态合并或路径不敏感的分析策略。Cppcheck的性能也相对稳定，符合其以模式匹配为主的轻量级分析特性。

#### 4.4.2 函数数量测试结果


![](../image/static_performance_plot/函数数量影响_cpu_performance.png)
![](../image/static_performance_plot/函数数量影响_mem_performance.png)
![](../image/static_performance_plot/函数数量影响_throughput.png)

**分析**：在代码规模维度上，所有分析器均表现出良好的扩展性。MIAYC的CPU时间与内存消耗随函数数量的增加呈**近似线性增长**，表明其过程间分析的开销是可控的。其性能增长曲线斜率介于Cppcheck和CSA之间，整体性能表现稳健。热力图进一步验证，在固定的低分支深度下，函数数量的增加对MIAYC的性能影响是线性的，并未出现超线性增长。


![](../image/static_performance_plot/函数数量影响_cputime_s_heatmap.png)
![](../image/static_performance_plot/函数数量影响_maxmemory_mb_heatmap.png)

可以观察到各个因素对于MIAYC的影响力类似与Cppcheck，MIAYC对分支的敏感程度最高。CSA可能存在分支优化等各种各样的优化，导致其对各种环境的抗逆性较强。

#### 4.4.3 指针别名数量测试结果

![](../image/static_performance_plot/指针别名影响_cpu_performance.png)
![](../image/static_performance_plot/指针别名影响_mem_performance.png)
![](../image/static_performance_plot/指针别名影响_throughput.png)

**分析**：数据流复杂度对不同工具的影响呈现显著分化。Cppcheck的性能对指针别名数量极为敏感，其CPU时间随别名数量增加而急剧上升。与之形成鲜明对比的是，MIAYC与CSA均表现出优异的**鲁棒性**，其性能曲线非常平缓。尤其是MIAYC，其CPU时间和内存消耗相比其他两个工具更低，这证明了MIAYC的内存模型和符号执行引擎能够高效地处理复杂的指针别名场景，而不会导致状态过度膨胀或分析效率下降。


![](../image/static_performance_plot/指针别名影响_cputime_s_heatmap.png)
![](../image/static_performance_plot/指针别名影响_maxmemory_mb_heatmap.png)

### 4.5 结论 

综合以上三个维度的深度性能评估，我们可以为MIAYC静态分析器构建一个清晰的性能表述，并揭示其在静态分析领域的设计权衡：

1.  **性能特征总结**：
    *   **MIAYC是一款对数据流复杂度鲁棒，但对控制流复杂度敏感的分析器**。它能够高效地处理包含大量指针别名的复杂数据流，性能表现稳定且优于同类工具。然而，其性能在面对深层嵌套的控制流时会因路径爆炸而急剧下降，这是其当前最主要的性能瓶瓶颈。在代码规模扩展性方面，MIAYC表现出可预测的线性增长，具备分析大规模代码的潜力。

2.  **与同类工具的比较**：
    *   **相较于Cppcheck**：MIAYC在牺牲了一部分速度的同时，换取了在处理复杂数据流和过程间分析时无与伦比的深度和精度。Cppcheck追求极致的速度，但在分析深度上做出妥协。
    *   **相较于CSA**：MIAYC在数据流处理上与CSA同样强大，但在控制流处理的鲁棒性上不及CSA。这表明CSA可能集成了更成熟的路径剪枝或状态合并技术。然而，在低至中等复杂度的场景下，MIAYC的整体性能开销通常低于CSA。

3.  **设计权衡与未来方向**：
    *   MIAYC的性能表现完美诠释了静态分析中**精度、性能与扩展性**之间的经典权衡。其高精度的符号执行引擎赋予了它强大的漏洞检测能力（如Juliet测试集所示），但同时也使其对路径数量的变化更为敏感。
    *   未来的优化方向应明确聚焦于**提升控制流处理效率**。可行的改进策略包括：
        *   **引入状态合并（State Merging）**：在控制流交汇点（如`if-else`语句结束后），将来自不同分支的程序状态进行合并，以减少需要维护的状态总数。
        *   **设置分析深度/时间限制**：为单个函数的分析设置资源上限，防止在极端复杂的函数中耗尽资源，保证整体分析任务的完成。

通过对这些瓶颈进行针对性优化，MIAYC有望在保持其高精度优势的同时，进一步提升其性能与可扩展性，成为一款更加均衡和强大的静态分析工具。