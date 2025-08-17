# MIAYC Dynamic测试文档

## Juliet Test Suite

编写脚本compile_with_asan.py用来测试经过MIAYC优化的Asan再动态测试中的性能：

```python
# static/scripts/compile_with_asan.py
...
def process_file(
    input_ll: Path,
    output_dir: Path,
    skip_executables: bool = False,
    run_executables: bool = False,
    save_files: bool = False,
) -> Dict[str, any]:
    """处理单个.ll文件，执行编译、分析和对比

    参数:
        input_ll: 输入的.ll文件路径
        output_dir: 输出目录
        skip_executables: 如果为True，不会生成可执行文件，只统计插桩数量
        run_executables: 如果为True，会运行生成的可执行文件进行测试
        save_files: 如果为True，会保存生成的IR和可执行文件到输出目录

    返回: 包含插桩数量和测试结果的字典
    """
    print("-" * 60)
    print(f"Processing file: {input_ll.name}")

    # 为每个文件创建输出子目录
    file_output_dir = output_dir / input_ll.stem
    if save_files:
        file_output_dir.mkdir(parents=True, exist_ok=True)

    # 用于返回的插桩数量字典
    result = {
        "file_name": input_ll.name,
        "std_count": 0,
        "miayc_count": 0,
        "is_bad_sample": "bad" in input_ll.name.lower(),
        "is_good_sample": "good" in input_ll.name.lower(),
        "std_detected": False,
        "miayc_detected": False,
    }

    # 使用临时目录处理中间文件，除非需要保存
    with tempfile.TemporaryDirectory() as temp_dir_str:
        # 如果需要保存文件，使用实际输出目录；否则使用临时目录
        work_dir = file_output_dir if save_files else Path(temp_dir_str)

        # --- 1. 分析标准 Clang + ASan 的插桩数量 ---
        print(
            f"\n[1/3] Analyzing standard Clang + ASan instrumentation for {input_ll.name}..."
        )
        std_inst_ll = work_dir / f"{input_ll.stem}.std.inst.ll"

        # 生成插桩后的 .ll 文件
        cmd_std_ll = [
            CLANG_PATH,
            "-S",
            "-emit-llvm",
            "-fsanitize=address",
            "-O0",
            "-o",
            std_inst_ll,
            input_ll,
        ]
        success, _, _ = run_command(cmd_std_ll)
        if not success:
            print(f"  [FAIL] Could not generate standard instrumented LLVM IR.")
            return result

        # 统计插桩数量
        std_count = count_asan_instrumentation(std_inst_ll)
        result["std_count"] = std_count
        print(f"  - Standard ASan instrumentations: {std_count}")

        # --- 2. MIAYC 静态分析 + 定制 Clang + ASan 插桩数量 ---
        print(f"\n[2/3] Analyzing MIAYC + ASan instrumentation for {input_ll.name}...")
        miayc_meta_ll = work_dir / f"{input_ll.stem}.miayc.meta.ll"
        miayc_inst_ll = work_dir / f"{input_ll.stem}.miayc.inst.ll"

        # 运行静态分析器
        cmd_miayc_static = [
            MIAYC_STATIC_PATH,
            "-m",
            miayc_meta_ll,
            input_ll,
        ]
        success, _, _ = run_command(cmd_miayc_static)
        if not success:
            print(f"  [FAIL] MIAYC static analysis failed.")
            return result

        # 生成插桩后的 .ll 文件
        cmd_miayc_ll = [
            CHANGED_CLANG_PATH,
            "-S",
            "-emit-llvm",
            "-O0",
            "-fsanitize=address",
            "-o",
            miayc_inst_ll,
            miayc_meta_ll,
        ]
        success, _, _ = run_command(cmd_miayc_ll)
        if not success:
            print(f"  [FAIL] Could not generate MIAYC instrumented LLVM IR.")
            return result

        # 统计插桩数量
        miayc_count = count_asan_instrumentation(miayc_inst_ll)
        result["miayc_count"] = miayc_count
        print(f"  - MIAYC + ASan instrumentations: {miayc_count}")

        # 计算减少率
        if std_count > 0:
            reduction = std_count - miayc_count
            reduction_percent = (reduction / std_count) * 100
            print(
                f"  - Instrumentation reduction: {reduction} calls ({reduction_percent:.2f}%)"
            )

        # 如果不需要生成可执行文件，直接返回
        if skip_executables:
            return result

        # --- 3. 生成可执行文件（以及可选的运行测试） ---
        std_exe = work_dir / f"{input_ll.stem}.std.exe"
        miayc_exe = work_dir / f"{input_ll.stem}.miayc.exe"
        no_asan_exe = work_dir / f"{input_ll.stem}.std.no-asan.exe"

        # 编译无ASan可执行文件
        cmd_no_asan_exe = [
            CLANG_PATH,
            "-lm",
            "-O0",
            "-o",
            no_asan_exe,
            input_ll,
        ]
        success, _, _ = run_command(cmd_no_asan_exe)
        if not success:
            print(f"  [FAIL] Could not compile no ASan executable.")
            return result

        # 编译标准ASan可执行文件
        cmd_std_exe = [
            CLANG_PATH,
            "-lm",
            "-fsanitize=address",
            "-O0",
            "-o",
            std_exe,
            input_ll,
        ]
        success, _, _ = run_command(cmd_std_exe)
        if not success:
            print(f"  [FAIL] Could not compile standard executable.")
            return result

        # 编译MIAYC ASan可执行文件
        cmd_miayc_exe = [
            CHANGED_CLANG_PATH,
            "-lm",
            "-fsanitize=address",
            "-O0",
            "-o",
            miayc_exe,
            miayc_meta_ll,
        ]
        success, _, _ = run_command(cmd_miayc_exe)
        if not success:
            print(f"  [FAIL] Could not compile MIAYC executable.")
            return result

        # 保存文件路径到结果中
        if save_files:
            result["std_inst_ll_path"] = str(std_inst_ll)
            result["miayc_meta_ll_path"] = str(miayc_meta_ll)
            result["miayc_inst_ll_path"] = str(miayc_inst_ll)
            result["std_exe_path"] = str(std_exe)
            result["miayc_exe_path"] = str(miayc_exe)

            print(f"\nGenerated files saved to: {file_output_dir}")
            print(f"  - Standard ASan IR: {std_inst_ll}")
            print(f"  - MIAYC meta IR: {miayc_meta_ll}")
            print(f"  - MIAYC instrumented IR: {miayc_inst_ll}")
            print(f"  - Standard ASan executable: {std_exe}")
            print(f"  - MIAYC ASan executable: {miayc_exe}")

        # 如果需要运行可执行文件进行测试
        if run_executables:
            print(f"\n[3/3] Running executables to detect errors in {input_ll.name}...")

            # 设置环境变量以便容易检测ASan报错
            env = os.environ.copy()
            env["ASAN_OPTIONS"] = "exitcode=77:abort_on_error=1,detect_leaks=0"

            # 运行标准ASan可执行文件并检测错误
            print(f"  Running standard ASan executable...")
            try:
                subprocess.run([str(std_exe)], env=env, check=True, timeout=10)
                std_detected = False
                print(f"  - Standard ASan: No errors detected")
            except subprocess.CalledProcessError as e:
                std_detected = e.returncode != 0
                print(
                    f"  - Standard ASan: {'Error detected' if std_detected else f'Process failed with code {e.returncode}'}"
                )
            except subprocess.TimeoutExpired:
                print(f"  - Standard ASan: Process timed out after 5 seconds")
                std_detected = False

            # 运行MIAYC ASan可执行文件并检测错误
            print(f"  Running MIAYC ASan executable...")
            try:
                subprocess.run([str(miayc_exe)], env=env, check=True, timeout=10)
                miayc_detected = False
                print(f"  - MIAYC ASan: No errors detected")
            except subprocess.CalledProcessError as e:
                miayc_detected = e.returncode != 0
                print(
                    f"  - MIAYC ASan: {'Error detected' if miayc_detected else f'Process failed with code {e.returncode}'}"
                )
            except subprocess.TimeoutExpired:
                print(f"  - MIAYC ASan: Process timed out after 5 seconds")
                miayc_detected = False

            # 保存结果
            result["std_detected"] = std_detected
            result["miayc_detected"] = miayc_detected

            # 判断检测结果是否正确
            is_bad = result["is_bad_sample"]
            is_good = result["is_good_sample"]

            if is_bad or is_good:  # 如果是明确的测试样本
                std_correct = (is_bad and std_detected) or (
                    is_good and not std_detected
                )
                miayc_correct = (is_bad and miayc_detected) or (
                    is_good and not miayc_detected
                )

                result["std_correct"] = std_correct
                result["miayc_correct"] = miayc_correct

                print(
                    f"  - Standard ASan detection {'CORRECT' if std_correct else 'INCORRECT'} for {'BAD' if is_bad else 'GOOD'} sample"
                )
                print(
                    f"  - MIAYC ASan detection {'CORRECT' if miayc_correct else 'INCORRECT'} for {'BAD' if is_bad else 'GOOD'} sample"
                )
        else:
            print(
                "\n[3/3] Skipping execution test. Executables are ready for manual testing."
            )

    print("-" * 60)
    return result


...


if __name__ == "__main__":
    main()

```

我们对Juliet test suite的所有IR文件使用这个脚本进行批量分析，得到的结果部分如下：

```shell
MERGED ANALYSIS RESULTS
================================================================================
Total files analyzed: 5016
  - Bad samples: 2508
  - Good samples: 2508
  - Unclassified samples: 0

INSTRUMENTATION STATISTICS:
Total Standard ASan instrumentations: 100950
Total MIAYC + ASan instrumentations: 24831
Total instrumentation reduction: 76119 calls (75.40%)

ERROR DETECTION STATISTICS:

Standard ASan Performance Metrics:
  - True Positives (TP): 2249
  - False Positives (FP): 0
  - True Negatives (TN): 2508
  - False Negatives (FN): 259
  - Accuracy: 0.9484
  - Precision: 1.0000
  - Recall: 0.8967
  - F1 Score: 0.9456

MIAYC ASan Performance Metrics:
  - True Positives (TP): 2006
  - False Positives (FP): 0
  - True Negatives (TN): 2508
  - False Negatives (FN): 502
  - Accuracy: 0.8999
  - Precision: 1.0000
  - Recall: 0.7998
  - F1 Score: 0.8888

Overall Detection Accuracy:
Standard ASan correct detections: 4757/5016 (94.84%)
MIAYC ASan correct detections: 4514/5016 (89.99%)

DETAILED DETECTION ANALYSIS:
Bad samples (should detect errors):
  - Standard ASan: 2249/2508 (89.67%)
  - MIAYC ASan: 2006/2508 (79.98%)
Good samples (should NOT detect errors):
  - Standard ASan: 2508/2508 (100.00%)
  - MIAYC ASan: 2508/2508 (100.00%)

Detailed results saved to: cwe121_asan/analysis_results.csv
================================================================================
```

所有结果保存在juliet-test中report目录下的CWE*_asan下

## SPEC CPU 2006

编写编译脚本编译SPEC CPU 2006的测试程序：
```shell
...
compile_benchmark_parallel() {
    local benchmark=$1
    local bench_dir="$SPEC_ROOT/benchspec/CPU2006/$benchmark"
    local src_dir="$bench_dir/src"
    local output_file="$OUTPUT_DIR/${benchmark}.ll"
    local log_file="$OUTPUT_DIR/logs/${benchmark}.log"
    
    # 重定向输出到日志文件
    exec 3>&1 4>&2
    if [ "$VERBOSE" = false ]; then
        exec 1>>"$log_file" 2>&1
    fi
    
    echo "[$(date '+%H:%M:%S')] 开始编译 $benchmark"
    
    if [ ! -d "$src_dir" ]; then
        echo "错误: 源码目录不存在: $src_dir"
        exec 1>&3 2>&4
        return 1
    fi
    
    cd "$src_dir"
    
    # 查找源文件
    local source_files=($(find . -name "*.c" -o -name "*.cpp" -o -name "*.cc" -o -name "*.cxx"))
    
    if [ ${#source_files[@]} -eq 0 ]; then
        echo "错误: 未找到源文件"
        exec 1>&3 2>&4
        return 1
    fi
    
    # 编译所有源文件到 bitcode
    local bc_files=()
    local failed=false
    
    for src_file in "${source_files[@]}"; do
        local ext="${src_file##*.}"
        local bc_file="${src_file%.*}.bc"
        
        local compiler="clang"
        local flags="$OPTIMIZATION -g -emit-llvm -c -DNDEBUG -Wno-error -w -I$src_dir"

        if [[ "$ext" == "cpp" || "$ext" == "cc" || "$ext" == "cxx" ]]; then
            compiler="clang++"
            flags="$flags "
        fi
        
        if ! $compiler $flags "$src_file" -o "$bc_file"; then
            echo "编译失败: $src_file"
            failed=true
            continue
        fi
        
        bc_files+=("$bc_file")
    done
    
    if [ "$failed" = true ] || [ ${#bc_files[@]} -eq 0 ]; then
        echo "错误: $benchmark 编译失败"
        exec 1>&3 2>&4
        return 1
    fi
    
    # 链接和生成 .ll
    if llvm-link "${bc_files[@]}" -o "${benchmark}.bc" && \
       llvm-dis "${benchmark}.bc" -o "$output_file"; then
        
        echo "[$(date '+%H:%M:%S')] ✓ $benchmark 编译成功"
        
        # 清理临时文件
        rm -f "${bc_files[@]}" "${benchmark}.bc"
        
        exec 1>&3 2>&4
        return 0
    else
        echo "错误: 链接失败"
        exec 1>&3 2>&4
        return 1
    fi
}
...
```

随后编写测试脚本对其展开性能测试

```python

# static/test/llvm_ir run.py

def calculate_metrics(results: List[Dict]) -> Dict:
    metrics = {}

    # 获取各版本结果
    orig_result = next(
        (r for r in results if r["version"] == "orig" and r["success"]), None
    )
    asan_result = next(
        (r for r in results if r["version"] == "asan" and r["success"]), None
    )
    miayc_result = next(
        (r for r in results if r["version"] == "miayc" and r["success"]), None
    )

    # 计算开销比率
    if orig_result and asan_result:
        asan_overhead = (asan_result["avg_time"] / orig_result["avg_time"] - 1) * 100
        metrics["asan_overhead"] = asan_overhead

    if orig_result and miayc_result:
        miayc_overhead = (miayc_result["avg_time"] / orig_result["avg_time"] - 1) * 100
        metrics["miayc_overhead"] = miayc_overhead

    # 计算miayc相对于asan的优化率
    if asan_result and miayc_result:
        # 正值表示优化了多少百分比，负值表示性能下降了多少百分比
        miayc_improvement = (
            1 - miayc_result["avg_time"] / asan_result["avg_time"]
        ) * 100
        metrics["miayc_improvement"] = miayc_improvement

        # 如果两者都有orig基线，计算标准化的开销减少
        if "asan_overhead" in metrics and "miayc_overhead" in metrics:
            if metrics["asan_overhead"] > 0:  # 防止除零
                overhead_reduction = (
                    (metrics["asan_overhead"] - metrics["miayc_overhead"])
                    / metrics["asan_overhead"]
                    * 100
                )
                metrics["overhead_reduction"] = overhead_reduction

    return metrics
...

```

运行结果再测试数据中的performance目录下，结果部分如下：

```csv
benchmark,version,successful_runs,total_runs,min_time,max_time,avg_time,stddev
401.bzip2,orig,3,3,41.56046772003174,50.97536563873291,47.13597170511881,4.941723817455813
401.bzip2,asan,3,3,79.42653155326843,89.04419159889221,84.43417096138,4.82114319465277
401.bzip2,miayc,3,3,50.711769104003906,56.12717008590698,54.05669355392456,2.924004970986202
```

绘制成图像如下：

![](../image/dynamic_flowchart/all_benchmarks_performance.png)