#!/usr/bin/env python3
import os
import glob
import re
import sys
import argparse

def inject_code_to_c_files(base_dir, target, random_free=False):
    """在指定的测试集中的C文件中插入代码"""
    
    # 检测是否是Juliet测试集
    if os.path.exists(os.path.join(base_dir, "testcases")):
        print("Detected Juliet Test Suite")
        inject_code_to_juliet(base_dir, target, random_free)
    
    # 检测是否是CPU2006测试集  
    elif os.path.exists(os.path.join(base_dir, "benchspec", "CPU2006")):
        print("Detected SPEC CPU2006")
        inject_code_to_cpu2006(base_dir, target, random_free)
    
    else:
        print(f"Unknown test suite structure in {base_dir}")
        sys.exit(1)

def inject_code_to_juliet(base_dir, cwe_number, random_free=False):
    """在指定CWE的所有C文件中插入代码"""
    pattern = os.path.join(base_dir, "testcases", f"CWE{cwe_number}_*", "**", "*.c")
    c_files = glob.glob(pattern, recursive=True)
    
    print(f"Found {len(c_files)} C files for CWE{cwe_number}")
    
    for c_file in c_files:
        inject_code_to_file(c_file, random_free)

def inject_code_to_cpu2006(base_dir, benchmark_names, random_free=False):
    """在指定CPU2006 benchmark的main文件中插入代码"""
    if isinstance(benchmark_names, str):
        benchmark_names = [benchmark_names]
    
    benchmarks_dir = os.path.join(base_dir, "benchspec", "CPU2006")
    
    for benchmark_name in benchmark_names:
        # 查找匹配的benchmark目录
        benchmark_dirs = []
        if benchmark_name == "all":
            # 如果是all，找到所有benchmark目录
            for item in os.listdir(benchmarks_dir):
                if os.path.isdir(os.path.join(benchmarks_dir, item)) and item[0].isdigit():
                    benchmark_dirs.append(item)
        else:
            # 检查是否存在完整名称或部分匹配
            for item in os.listdir(benchmarks_dir):
                if item == benchmark_name or item.startswith(benchmark_name + "."):
                    benchmark_dirs.append(item)
                    break
        
        if not benchmark_dirs:
            print(f"Warning: Benchmark {benchmark_name} not found in {benchmarks_dir}")
            continue
        
        for benchmark_dir in benchmark_dirs:
            inject_code_to_single_benchmark(benchmarks_dir, benchmark_dir, random_free)

def inject_code_to_single_benchmark(benchmarks_dir, benchmark_dir, random_free=False):
    """在单个benchmark中注入代码"""
    benchmark_path = os.path.join(benchmarks_dir, benchmark_dir)
    src_dir = os.path.join(benchmark_path, "src")
    
    if not os.path.exists(src_dir):
        print(f"Warning: Source directory not found for {benchmark_dir}")
        return
    
    print(f"Processing benchmark: {benchmark_dir}")
    
    # 读取object.pm文件获取源文件列表
    object_pm_path = os.path.join(benchmark_path, "Spec", "object.pm")
    main_files = find_main_files_from_object_pm(object_pm_path, src_dir)
    
    if not main_files:
        # 如果没找到object.pm或解析失败，尝试查找常见的main文件
        main_files = find_main_files_fallback(src_dir)
    
    if not main_files:
        print(f"Warning: No main files found for {benchmark_dir}")
        return
    
    print(f"Found {len(main_files)} main file(s) in {benchmark_dir}: {[os.path.basename(f) for f in main_files]}")
    
    if random_free:
        # For random-free mode, scan all source files in the src directory
        print(f"Random-free mode: scanning all source files in {benchmark_dir}")
        all_c_files = []
        for file in os.listdir(src_dir):
            if file.endswith('.c'):
                all_c_files.append(os.path.join(src_dir, file))
        
        for c_file in all_c_files:
            inject_code_to_file(c_file, random_free)
    else:
        # Normal mode: only inject into main files
        for main_file in main_files:
            inject_code_to_file(main_file, random_free)

def find_main_files_from_object_pm(object_pm_path, src_dir):
    """从object.pm文件中找到main函数所在的源文件"""
    main_files = []
    
    if not os.path.exists(object_pm_path):
        return main_files
    
    try:
        with open(object_pm_path, 'r') as f:
            content = f.read()
        
        # 解析@sources数组
        sources_match = re.search(r'@sources\s*=\s*qw\((.*?)\);', content, re.DOTALL)
        if not sources_match:
            # 尝试另一种格式
            sources_match = re.search(r'@sources\s*=\s*\((.*?)\);', content, re.DOTALL)
        
        if sources_match:
            sources_text = sources_match.group(1)
            # 提取所有源文件名
            source_files = re.findall(r'(\w+\.c)', sources_text)
            
            # 常见的main文件名 - 优先检查这些
            common_main_files = ['main.c', 'spec.c', 'bzip2.c', 'mcf.c']
            
            # 首先在常见文件中查找
            for common_file in common_main_files:
                if common_file in source_files:
                    file_path = os.path.join(src_dir, common_file)
                    if os.path.exists(file_path) and has_main_function(file_path):
                        main_files.append(file_path)
            
            # 如果在常见文件中找到了main函数，就不再搜索其他文件
            if main_files:
                return main_files
            
            # 只有在常见文件中没有找到时，才检查其他源文件
            print(f"Warning: No main function found in common files from object.pm, checking other source files")
            for source_file in source_files:
                if source_file not in common_main_files:  # 跳过已经检查过的常见文件
                    file_path = os.path.join(src_dir, source_file)
                    if os.path.exists(file_path) and has_main_function(file_path):
                        main_files.append(file_path)
    
    except Exception as e:
        print(f"Error parsing {object_pm_path}: {e}")
    
    return main_files

def find_main_files_fallback(src_dir):
    """当无法从object.pm解析时，查找包含main函数的文件"""
    main_files = []
    
    # 常见的main文件名 - 优先使用这些文件
    common_main_files = ['main.c', 'spec.c', 'bzip2.c', 'mcf.c']
    
    # 首先检查常见的main文件名
    for filename in common_main_files:
        file_path = os.path.join(src_dir, filename)
        if os.path.exists(file_path) and has_main_function(file_path):
            main_files.append(file_path)
    
    # 如果在常见文件中找到了main函数，就不再搜索其他文件
    if main_files:
        return main_files
    
    # 只有在常见文件中没有找到main函数时，才搜索所有.c文件
    print(f"Warning: No main function found in common files, searching all .c files in {src_dir}")
    for file in os.listdir(src_dir):
        if file.endswith('.c'):
            file_path = os.path.join(src_dir, file)
            if has_main_function(file_path):
                main_files.append(file_path)
    
    return main_files

def has_main_function(file_path):
    """检查文件是否包含main函数"""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
        
        # 查找main函数的多种可能形式
        main_patterns = [
            r'\bint\s+main\s*\(',
            r'\bvoid\s+main\s*\(',
            r'\bmain\s*\(',
            # 添加对旧式C函数定义的支持
            r'\bint\s*\n\s*main\s*\(',
            r'\bmain\s*\([^)]*\)\s*\n[^{]*{',
        ]
        
        for pattern in main_patterns:
            if re.search(pattern, content, re.MULTILINE | re.DOTALL):
                return True
        
        return False
    
    except Exception as e:
        print(f"Error checking main function in {file_path}: {e}")
        return False

def inject_code_to_file(file_path, random_free=False):
    """在单个C文件中插入代码"""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
        
        # 检查是否已经注入过代码（避免重复注入）
        if "/* INJECTED INCLUDES START */" in content or "/* RANDOM FREE INJECTION START */" in content:
            print(f"Code already injected in {file_path}, skipping...")
            return
        
        modified_content = content
        
        if random_free:
            # Random free mode: replace free() calls with probabilistic ones
            modified_content = inject_random_free(modified_content)
        else:
            # Normal mode: inject sampler.h and INJECTED_CODE macro
            # 1. 插入#include语句到最后一个#include后面
            modified_content = inject_includes(modified_content)
            
            # 2. 插入INJECTED_CODE宏到main函数的开头
            modified_content = inject_main_code(modified_content)
        
        # 写入修改后的文件
        with open(file_path, 'w') as f:
            f.write(modified_content)
        
        action_type = "Random free injection" if random_free else "Code injection"
        print(f"{action_type} completed for {file_path}")
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

def inject_includes(content):
    """在适当的位置插入sampler.h包含语句"""
    # 要注入的include语句
    injected_include = '#include "sampler.h"'
    
    # 检查是否已经注入过
    if "INJECTED INCLUDES START" in content:
        print("Code already injected, skipping...")
        return content
    
    # 尝试找到合适的插入位置
    lines = content.split('\n')
    insert_line = -1
    
    # 策略1: 查找连续的#include块的末尾
    last_include_line = -1
    for i, line in enumerate(lines):
        if re.match(r'^\s*#include\s*[<"][^>"]*[>"]', line.strip()):
            last_include_line = i
    
    if last_include_line >= 0:
        # 检查最后一个#include之后的几行，确保不在数组或结构体定义中
        for i in range(last_include_line + 1, min(len(lines), last_include_line + 10)):
            line = lines[i].strip()
            # 跳过空行和注释
            if not line or line.startswith('//') or line.startswith('/*'):
                continue
            # 如果遇到数组初始化、结构体定义、枚举等，说明不适合插入
            if ('{' in line and '}' not in line) or line.endswith(',') or 'static const' in line:
                break
            # 如果是函数声明、变量声明等，这里是合适的位置
            if ';' in line or line.startswith('typedef') or line.startswith('extern'):
                insert_line = i
                break
        
        if insert_line == -1:
            insert_line = last_include_line + 1
    else:
        # 策略2: 如果没有#include，在第一个非注释、非预处理指令的行前插入
        for i, line in enumerate(lines):
            stripped = line.strip()
            if (stripped and 
                not stripped.startswith('//') and 
                not stripped.startswith('/*') and 
                not stripped.startswith('#') and
                not stripped.startswith('*')):
                insert_line = i
                break
    
    if insert_line == -1:
        # 如果都没找到，插入到开头
        insert_line = 0
    
    # 构造要插入的#include代码
    injected_lines = [
        "/* INJECTED INCLUDES START */",
        injected_include,
        "/* INJECTED INCLUDES END */",
        ""
    ]
    
    # 插入代码
    new_lines = lines[:insert_line] + injected_lines + lines[insert_line:]
    return '\n'.join(new_lines)

def inject_main_code(content):
    """在main函数的开头插入INJECTED_CODE宏"""
    # 查找main函数的多种可能形式
    main_patterns = [
        r'(int\s+main\s*\([^)]*\)\s*{)',
        r'(void\s+main\s*\([^)]*\)\s*{)',
        r'(main\s*\([^)]*\)\s*{)',
        # 添加对旧式C函数定义的支持
        r'(int\s*\n\s*main\s*\([^)]*\)\s*\n[^{]*{)',
        r'(main\s*\([^)]*\)\s*\n[^{]*{)',
    ]
    
    for pattern in main_patterns:
        matches = list(re.finditer(pattern, content, re.MULTILINE | re.DOTALL))
        
        if matches:
            # 使用第一个匹配的main函数
            match = matches[0]
            insert_pos = match.end()
            
            # 构造要插入的INJECTED_CODE宏
            injected_code = f"\n    /* INJECTED MAIN CODE START */\n    INJECTED_CODE;\n    /* INJECTED MAIN CODE END */\n"
            
            # 插入代码
            new_content = content[:insert_pos] + injected_code + content[insert_pos:]
            return new_content
    
    print("No main function found, cannot inject main code")
    return content

def inject_random_free(content):
    """将free()函数替换为概率触发的版本"""
    # 首先添加必要的include
    modified_content = inject_stdlib_include(content)
    
    # 查找并替换free()函数调用
    # 匹配独立的free()调用，不匹配如myfree()等函数
    free_pattern = r'\bfree\s*\(\s*([^)]+)\s*\)\s*;'
    
    def replace_free(match):
        freed_var = match.group(1)
        replacement = f'''/* RANDOM FREE INJECTION START */
    if (random() % 2 == 0) {{
        free({freed_var});
    }}
    /* RANDOM FREE INJECTION END */'''
        return replacement
    
    # 执行替换
    modified_content = re.sub(free_pattern, replace_free, modified_content)
    
    return modified_content

def inject_stdlib_include(content):
    """添加stdlib.h包含语句（用于random()函数和free()）"""
    # 检查是否已经包含了stdlib.h
    if re.search(r'#include\s*[<"]stdlib\.h[>"]', content):
        print("stdlib.h already included, skipping...")
        return content
    
    # 要注入的include语句
    injected_include = '#include <stdlib.h>'
    
    # 尝试找到合适的插入位置
    lines = content.split('\n')
    insert_line = -1
    
    # 策略1: 查找连续的#include块的末尾
    last_include_line = -1
    for i, line in enumerate(lines):
        if re.match(r'^\s*#include\s*[<"][^>"]*[>"]', line.strip()):
            last_include_line = i
    
    if last_include_line >= 0:
        insert_line = last_include_line + 1
    else:
        # 策略2: 如果没有#include，在第一个非注释、非预处理指令的行前插入
        for i, line in enumerate(lines):
            stripped = line.strip()
            if (stripped and 
                not stripped.startswith('//') and 
                not stripped.startswith('/*') and 
                not stripped.startswith('#') and
                not stripped.startswith('*')):
                insert_line = i
                break
    
    if insert_line == -1:
        # 如果都没找到，插入到开头
        insert_line = 0
    
    # 构造要插入的#include代码
    injected_lines = [
        "/* RANDOM FREE INJECTION START */",
        injected_include,
        "/* RANDOM FREE INJECTION END */",
        ""
    ]
    
    # 插入代码
    new_lines = lines[:insert_line] + injected_lines + lines[insert_line:]
    return '\n'.join(new_lines)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Inject monitoring code or replace free() calls in test suites",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    
    parser.add_argument("base_dir", help="Base directory of the test suite")
    parser.add_argument("target", help="Target identifier (CWE number for Juliet, benchmark names for CPU2006)")
    parser.add_argument("--random-free", action="store_true", 
                       help="Replace free() calls with probabilistic versions (50%% chance)")
    
    args = parser.parse_args()
    
    print("Starting code injection script...")
    print(f"Base directory: {args.base_dir}")
    print(f"Target: {args.target}")
    print(f"Random free mode: {args.random_free}")
    
    # 检查基础目录是否存在
    if not os.path.exists(args.base_dir):
        print(f"Error: Base directory {args.base_dir} not found")
        sys.exit(1)
    
    # 检测测试集类型并处理target参数
    if os.path.exists(os.path.join(args.base_dir, "testcases")):
        # Juliet测试集：target应该是CWE数字
        try:
            cwe_number = int(args.target)
            inject_code_to_c_files(args.base_dir, cwe_number, args.random_free)
            print(f"Code injection completed for CWE{cwe_number}")
        except ValueError:
            print(f"Error: For Juliet test suite, target should be a CWE number, got: {args.target}")
            sys.exit(1)
    
    elif os.path.exists(os.path.join(args.base_dir, "benchspec", "CPU2006")):
        # CPU2006测试集：target可以是benchmark名称或逗号分隔的列表
        if args.target == "all":
            benchmark_names = ["all"]
        elif "," in args.target:
            benchmark_names = [name.strip() for name in args.target.split(",")]
        else:
            benchmark_names = [args.target]
        
        inject_code_to_c_files(args.base_dir, benchmark_names, args.random_free)
        print(f"Code injection completed for CPU2006 benchmarks: {benchmark_names}")
    
    else:
        print(f"Error: Unknown test suite structure in {args.base_dir}")
        sys.exit(1)
