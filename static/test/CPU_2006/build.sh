#!/bin/bash
# generate_llvm_ir_advanced.sh - 高级 LLVM IR 生成脚本

# 默认配置
DEFAULT_SPEC_ROOT="/home/qiuy/2025OS-proj248/static/test/CPU_2006/cpu2006-1.2"
DEFAULT_OUTPUT_DIR="/home/qiuy/2025OS-proj248/static/test/llvm_ir"
DEFAULT_OPTIMIZATION="-O0 -g -Wno-int-conversion -DSPEC_CPU -std=gnu89"

# 解析命令行参数
usage() {
    cat << EOF
用法: $0 [选项] [基准测试名称...]

选项:
    -s, --spec-root DIR     SPEC CPU2006 根目录 (默认: $DEFAULT_SPEC_ROOT)
    -o, --output DIR        输出目录 (默认: $DEFAULT_OUTPUT_DIR)
    -O, --optimization OPT  优化级别 (默认: $DEFAULT_OPTIMIZATION)
    -j, --jobs N           并行编译作业数 (默认: 4)
    -v, --verbose          详细输出
    -h, --help             显示此帮助信息

示例:
    $0                              # 编译所有基准测试
    $0 401.bzip2 403.gcc           # 只编译指定的基准测试
    $0 -O -O2 -j 8                 # 使用 O2 优化，8 个并行作业
EOF
}

# 参数解析
SPEC_ROOT="$DEFAULT_SPEC_ROOT"
OUTPUT_DIR="$DEFAULT_OUTPUT_DIR"
OPTIMIZATION="$DEFAULT_OPTIMIZATION"
JOBS=4
VERBOSE=false
SELECTED_BENCHMARKS=()

while [[ $# -gt 0 ]]; do
    case $1 in
        -s|--spec-root)
            SPEC_ROOT="$2"
            shift 2
            ;;
        -o|--output)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        -O|--optimization)
            OPTIMIZATION="$2"
            shift 2
            ;;
        -j|--jobs)
            JOBS="$2"
            shift 2
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        -*)
            echo "未知选项: $1"
            usage
            exit 1
            ;;
        *)
            SELECTED_BENCHMARKS+=("$1")
            shift
            ;;
    esac
done

# 如果没有指定基准测试，使用全部
if [ ${#SELECTED_BENCHMARKS[@]} -eq 0 ]; then
    SELECTED_BENCHMARKS=(
        "401.bzip2" "403.gcc" "429.mcf" "445.gobmk" "456.hmmer"
        "458.sjeng" "462.libquantum" "464.h264ref" "470.lbm" "482.sphinx3"
        "400.perlbench" "433.milc" "444.namd" "447.dealII" "450.soplex"
        "453.povray" "471.omnetpp" "473.astar" "483.xalancbmk"
    )
fi

# 创建输出目录
mkdir -p "$OUTPUT_DIR" "${OUTPUT_DIR}/logs"

# 编译函数（支持并行）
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

# 导出函数供 parallel 使用
export -f compile_benchmark_parallel
export SPEC_ROOT OUTPUT_DIR OPTIMIZATION VERBOSE

# 主函数
main() {
    echo "CPU2006 LLVM IR 生成器"
    echo "======================"
    echo "SPEC 根目录: $SPEC_ROOT"
    echo "输出目录: $OUTPUT_DIR"
    echo "优化级别: $OPTIMIZATION"
    echo "并行作业: $JOBS"
    echo "基准测试数量: ${#SELECTED_BENCHMARKS[@]}"
    echo

    # 检查 GNU parallel 是否可用
    if command -v parallel &> /dev/null; then
        echo "使用 GNU parallel 进行并行编译..."
        printf '%s\n' "${SELECTED_BENCHMARKS[@]}" | \
            parallel -j "$JOBS" --bar compile_benchmark_parallel {}
    else
        echo "顺序编译 (安装 GNU parallel 可加速编译)..."
        for benchmark in "${SELECTED_BENCHMARKS[@]}"; do
            compile_benchmark_parallel "$benchmark"
        done
    fi
    
    # 生成报告
    generate_report
}

# 生成详细报告
generate_report() {
    local report_file="$OUTPUT_DIR/compilation_report.md"
    
    cat > "$report_file" << EOF
# CPU2006 LLVM IR 编译报告

**生成时间:** $(date)
**编译配置:** $OPTIMIZATION
**并行作业:** $JOBS

## 编译结果

| 基准测试 | 状态 | 文件大小 | 指令数量 | 函数数量 |
|----------|------|----------|----------|----------|
EOF
    
    local success_count=0
    
    for benchmark in "${SELECTED_BENCHMARKS[@]}"; do
        local ll_file="$OUTPUT_DIR/${benchmark}.ll"
        
        if [ -f "$ll_file" ]; then
            local size=$(du -h "$ll_file" | cut -f1)
            local instructions=$(grep -c "^\s*%" "$ll_file" 2>/dev/null || echo "N/A")
            local functions=$(grep -c "^define " "$ll_file" 2>/dev/null || echo "N/A")
            
            echo "| $benchmark | ✅ 成功 | $size | $instructions | $functions |" >> "$report_file"
            ((success_count++))
        else
            echo "| $benchmark | ❌ 失败 | - | - | - |" >> "$report_file"
        fi
    done
    
    cat >> "$report_file" << EOF

## 统计摘要

- **成功编译:** $success_count/${#SELECTED_BENCHMARKS[@]}
- **成功率:** $(( success_count * 100 / ${#SELECTED_BENCHMARKS[@]} ))%
- **输出目录:** \`$OUTPUT_DIR\`
- **日志目录:** \`$OUTPUT_DIR/logs\`

## 使用方法

\`\`\`bash
# 运行静态分析器
your_analyzer $OUTPUT_DIR/401.bzip2.ll
\`\`\`
EOF
    
    echo
    echo "编译完成! 成功: $success_count/${#SELECTED_BENCHMARKS[@]}"
    echo "报告文件: $report_file"
}

# 执行主函数
main "$@"