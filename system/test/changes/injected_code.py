#!/usr/bin/env python3
import os
import glob
import re
import sys
import argparse

# Add the parent directory of this script's parent (i.e., .../system) to sys.path
script_dir = os.path.dirname(os.path.abspath(__file__))
system_dir = os.path.abspath(os.path.join(script_dir, '..', '..'))
if system_dir not in sys.path:
    sys.path.insert(0, system_dir)

from config import RANDOM_FREE_N_FACTOR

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
    
    if random_free:
        # Random free mode: 扫描所有源文件，对包含free()的文件进行random free注入
        print(f"Random free mode: scanning all source files in {benchmark_dir}")
        
        # 扫描所有C/C++源文件
        source_files = []
        for file in os.listdir(src_dir):
            if file.endswith(('.c', '.C', '.cc', '.cpp', '.cxx')):
                file_path = os.path.join(src_dir, file)
                source_files.append(file_path)
        
        print(f"Found {len(source_files)} source file(s) to check for free() calls")
        
        # 对每个源文件检查是否包含free()调用，如果有则进行random free注入
        free_files_count = 0
        for source_file in source_files:
            if has_free_calls(source_file):
                print(f"  Processing {os.path.basename(source_file)} (contains free() calls)")
                inject_random_free_only(source_file)
                free_files_count += 1
        
        print(f"Random free injection completed for {free_files_count} files containing free() calls")
        
        # 同时还需要对主文件进行正常的代码注入（sampler.h和INJECTED_CODE）
        main_files = find_main_files_fallback(src_dir)
        if main_files:
            print(f"Additionally injecting monitoring code into main file(s): {[os.path.basename(f) for f in main_files]}")
            for main_file in main_files:
                inject_code_to_file(main_file, random_free=False)  # 主文件不重复random_free
        
    else:
        # Normal mode: 只在main文件中注入代码
        main_files = find_main_files_fallback(src_dir)
        
        if not main_files:
            print(f"ERROR: No main file mapping found for {benchmark_dir} in the script's dictionary.")
            print("Please update the 'benchmark_to_main_files' dictionary in 'find_main_files_fallback'.")
            return

        print(f"Found {len(main_files)} main file(s) in {benchmark_dir}: {[os.path.basename(f) for f in main_files]}")
        
        for main_file in main_files:
            inject_code_to_file(main_file, random_free)


def find_main_files_fallback(src_dir):
    """通过预定义的映射查找包含main函数的文件。"""
    
    # benchmark名称到其主程序文件的映射
    # 这是查找主文件的权威来源
    # 列表中每一个文件都需要插入
    benchmark_to_main_files = {
        '401.bzip2': ['spec.c'],
        '403.gcc': ['main.c'],
        '429.mcf': ['mcf.c'],
        '433.milc': ['main.c'],
        '444.namd': ['main.C'],
        '445.gobmk': ['main.c'],
        '450.soplex': ['main.cc'],
        '453.povray': ['main.cpp'],
        '456.hmmer': ['hmmcalibrate.c'],
        '458.sjeng': ['main.c'],
        '462.libquantum': ['main.c'],
        '464.h264ref': ['lencod.c'],
        '470.lbm': ['main.c'],
        '471.omnetpp': ['main.cc'],
        '473.astar': ['main.cc'],
        '482.sphinx3': ['main.c'],
        '483.xalancbmk': ['Xalan.cpp'],
        # Fortran benchmarks
        '410.bwaves': ['main.f'],
        '416.gamess': ['gamess.f'],
        '434.zeusmp': ['zeusmp.f'],
        '435.gromacs': ['ebin.c', 'rbin.c'],    
        '436.cactusADM': ['main.F'],
        '437.leslie3d': ['main.f'],
        '447.dealII': ['main.cc'],
        '454.calculix': ['calculix.f'],
        '459.GemsFDTD': ['main.f'],
        '465.tonto': ['tonto.f'],
        '481.wrf': ['main.f']
    }
    
    # 从src_dir路径中提取benchmark的名称
    benchmark_name = os.path.basename(os.path.dirname(src_dir))
    main_filenames = benchmark_to_main_files.get(benchmark_name)
    
    if not main_filenames:
        return []

    found_files = []
    for main_filename in main_filenames:
        file_path = os.path.join(src_dir, main_filename)
        if os.path.exists(file_path):
            found_files.append(file_path)
        else:
            print(f"Warning: Mapped main file {file_path} does not exist.")
            
    # 我们信任此映射，不再调用has_main_function
    return found_files


def find_main_files_from_object_pm(object_pm_path, src_dir):
    """
    (DEPRECATED for main file finding, can be used for other purposes)
    从object.pm文件中找到main函数所在的源文件
    """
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
            
            # 优先检查 'spec.c'
            if 'spec.c' in source_files:
                file_path = os.path.join(src_dir, 'spec.c')
                if os.path.exists(file_path) and has_main_function(file_path):
                    return [file_path]  # 找到spec.c，立即返回

            # 如果没有spec.c，再检查其他文件
            for source_file in source_files:
                file_path = os.path.join(src_dir, source_file)
                if os.path.exists(file_path) and has_main_function(file_path):
                    print(f"Found main in {source_file}, returning.")
                    return [file_path] # 找到任何一个main文件就返回
    
    except Exception as e:
        print(f"Error parsing {object_pm_path}: {e}")
    
    return []


def find_main_files_fallback(src_dir):
    """通过预定义的映射查找包含main函数的文件。"""
    
    # benchmark名称到其主程序文件的映射
    # 这是查找主文件的权威来源
    benchmark_to_main_files = {
        '401.bzip2': ['spec.c'],
        '403.gcc': ['main.c'],
        '429.mcf': ['mcf.c'],
        '433.milc': ['main.c'],
        '444.namd': ['main.C'],
        '445.gobmk': ['main.c'],
        '450.soplex': ['main.cc'],
        '453.povray': ['main.cpp'],
        '456.hmmer': ['hmmcalibrate.c'],
        '458.sjeng': ['main.c'],
        '462.libquantum': ['main.c'],
        '464.h264ref': ['lencod.c'],
        '470.lbm': ['main.c'],
        '471.omnetpp': ['main.cc'],
        '473.astar': ['main.cc'],
        '482.sphinx3': ['main.c'],
        '483.xalancbmk': ['Xalan.cpp'],
        # Fortran benchmarks
        '410.bwaves': ['main.f'],
        '416.gamess': ['gamess.f'],
        '434.zeusmp': ['zeusmp.f'],
        '435.gromacs': ['main.f'],
        '436.cactusADM': ['main.F'],
        '437.leslie3d': ['main.f'],
        '447.dealII': ['main.cc'],
        '454.calculix': ['calculix.f'],
        '459.GemsFDTD': ['main.f'],
        '465.tonto': ['tonto.f'],
        '481.wrf': ['main.f']
    }
    
    # 从src_dir路径中提取benchmark的名称
    benchmark_name = os.path.basename(os.path.dirname(src_dir))
    main_filenames = benchmark_to_main_files.get(benchmark_name)
    
    if not main_filenames:
        return []

    found_files = []
    for main_filename in main_filenames:
        file_path = os.path.join(src_dir, main_filename)
        if os.path.exists(file_path):
            found_files.append(file_path)
        else:
            print(f"Warning: Mapped main file {file_path} does not exist.")
            
    # 我们信任此映射，不再调用has_main_function
    return found_files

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
    """当无法从object.pm解析时，通过预定义的映射查找包含main函数的文件。"""
    
    # benchmark名称到其主程序文件的映射
    # key是benchmark目录名中数字和名称的部分
    benchmark_to_main_file = {
        '401.bzip2': 'spec.c',
        '403.gcc': 'main.c',
        '429.mcf': 'mcf.c',
        '433.milc': 'main.c',
        '444.namd': 'main.C',
        '445.gobmk': 'main.c',
        '450.soplex': 'main.cc',
        '453.povray': 'main.cpp',
        '456.hmmer': 'hmmcalibrate.c',
        '458.sjeng': 'main.c',
        '462.libquantum': 'main.c',
        '464.h264ref': 'lencod.c',
        '470.lbm': 'main.c',
        '471.omnetpp': 'main.cc',
        '473.astar': 'main.cc',
        '482.sphinx3': 'main.c',
        '483.xalancbmk': 'Xalan.cpp',
        # Fortran benchmarks - a full list might be needed if they are ever processed
        '410.bwaves': 'main.f',
        '416.gamess': 'gamess.f',
        '434.zeusmp': 'zeusmp.f',
        '435.gromacs': 'main.f',
        '436.cactusADM': 'main.F',
        '437.leslie3d': 'main.f',
        '447.dealII': 'main.cc',
        '454.calculix': 'calculix.f',
        '459.GemsFDTD': 'main.f',
        '465.tonto': 'tonto.f',
        '481.wrf': 'main.f'
    }
    
    # 从src_dir路径中提取benchmark的名称
    # e.g., /path/to/benchspec/CPU2006/401.bzip2/src -> 401.bzip2
    benchmark_name = os.path.basename(os.path.dirname(src_dir))

    main_filename = benchmark_to_main_file.get(benchmark_name)
    
    if main_filename:
        file_path = os.path.join(src_dir, main_filename)
        if os.path.exists(file_path) and has_main_function(file_path):
            print(f"Found main function in '{main_filename}' for benchmark '{benchmark_name}' via predefined map.")
            return [file_path]
        else:
            print(f"Warning: Predefined main file '{main_filename}' not found or has no main function for '{benchmark_name}'.")

    # 如果映射中没有或者文件不存在，则退回到原来的通用搜索逻辑
    print(f"Warning: No predefined main file for '{benchmark_name}', falling back to generic search.")
    
    # 常见的main文件名 - 优先使用这些文件, spec.c 具有最高优先级
    common_main_files = ['spec.c', 'main.c', 'bzip2.c', 'mcf.c', 'control.c']
    
    # 首先检查常见的main文件名，找到第一个就返回
    for filename in common_main_files:
        file_path = os.path.join(src_dir, filename)
        if os.path.exists(file_path) and has_main_function(file_path):
            print(f"Found main function in '{filename}' via fallback, selecting it for injection.")
            return [file_path]
    
    # 只有在常见文件中没有找到main函数时，才搜索所有.c文件
    print(f"Warning: No main function found in common files, searching all .c files in {src_dir}")
    for file in os.listdir(src_dir):
        if file.endswith(('.c', '.C', '.cc', '.cpp', '.cxx')):
            file_path = os.path.join(src_dir, file)
            if has_main_function(file_path):
                print(f"Warning: Found main function in non-common file: {os.path.basename(file_path)}. Injecting it.")
                return [file_path]
    
    return []

def has_main_function(file_path):
    """检查文件是否包含main函数"""
    try:
        # 对于Fortran文件，我们假设它们包含主程序，暂时不进行检查
        if file_path.endswith(('.f', '.F', '.f90', '.F90')):
            return True
            
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        # 查找main函数的多种可能形式
        main_patterns = [
            # 现代C/C++函数定义
            r'\bint\s+main\s*\([^)]*\)\s*{',
            r'\bvoid\s+main\s*\([^)]*\)\s*{',
            r'\bmain\s*\([^)]*\)\s*{',
            # 旧式C函数定义 - 更精确的匹配
            r'\bint\s*\n\s*main\s*\([^)]*\)\s*\n[^{]*{',
            r'\bmain\s*\([^)]*\)\s*\n[^{]*{',
            # 带PARAMS宏的定义
            r'\bint\s+main\s+PARAMS\s*\([^)]*\)',
            # 函数声明后面有函数体的情况
            r'\bint\s+main\s*\([^)]*\)\s*;[\s\S]*?\bint\s*\n\s*main\s*\([^)]*\)\s*\n[^{]*{',
        ]
        
        for pattern in main_patterns:
            if re.search(pattern, content, re.MULTILINE | re.DOTALL):
                return True
        
        return False
    
    except Exception as e:
        print(f"Error checking main function in {file_path}: {e}")
        return False

def has_free_calls(file_path):
    """检查文件是否包含free()函数调用"""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        # 查找free()函数调用
        free_pattern = r'\bfree\s*\(\s*[^)]+\s*\)\s*;'
        
        # 检查是否有free()调用
        if re.search(free_pattern, content):
            return True
        
        return False
    
    except Exception as e:
        print(f"Error checking free calls in {file_path}: {e}")
        return False

def inject_code_to_file(file_path, random_free=False):
    """在单个C文件中插入代码"""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
        
        # 检查是否已经注入过代码（避免重复注入）
        already_has_includes = "/* INJECTED INCLUDES START */" in content
        already_has_random_free = "/* RANDOM FREE INJECTION START */" in content
        
        # 如果要求random_free但已经有random_free注入，或者已经有正常注入，就跳过
        if already_has_includes and (not random_free or already_has_random_free):
            print(f"Code already injected in {file_path}, skipping...")
            return
        
        modified_content = content
        
        # 执行正常的代码注入（sampler.h和INJECTED_CODE），如果还没有注入的话
        if not already_has_includes:
            # 1. 插入#include语句到最后一个#include后面
            modified_content = inject_includes(modified_content)
            
            # 2. 插入INJECTED_CODE宏到main函数的开头
            modified_content = inject_main_code(modified_content)
        
        # 如果启用了random_free模式，额外进行free()替换
        if random_free and not already_has_random_free:
            # Random free mode: replace free() calls with probabilistic ones
            modified_content = inject_random_free(modified_content)
        
        # 写入修改后的文件
        with open(file_path, 'w') as f:
            f.write(modified_content)
        
        action_type = "Random free injection" if random_free else "Code injection"
        print(f"{action_type} completed for {file_path}")
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

def inject_random_free_only(file_path):
    """只在文件中进行random free注入，不进行sampler.h和INJECTED_CODE注入"""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
        
        # 检查是否已经注入过random free
        already_has_random_free = "/* RANDOM FREE INJECTION START */" in content
        
        if already_has_random_free:
            print(f"Random free already injected in {file_path}, skipping...")
            return
        
        # 只进行random free注入
        modified_content = inject_random_free(content)
        
        # 写入修改后的文件
        with open(file_path, 'w') as f:
            f.write(modified_content)
        
        print(f"Random free injection completed for {file_path}")
        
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
    
    # 策略1: 查找连续的#include块的末尾，但要避开条件编译块
    last_global_include_line = -1
    conditional_depth = 0
    in_conditional = False
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        
        # 跟踪条件编译块
        if re.match(r'^\s*#\s*if', stripped):  # #if, #ifdef, #ifndef
            conditional_depth += 1
            in_conditional = True
        elif re.match(r'^\s*#\s*endif', stripped):
            conditional_depth -= 1
            if conditional_depth == 0:
                in_conditional = False
        elif re.match(r'^\s*#\s*else', stripped) or re.match(r'^\s*#\s*elif', stripped):
            # 在#else或#elif块中也算作条件编译
            pass
        
        # 检查是否是#include行，且不在条件编译块内
        if (re.match(r'^\s*#include\s*[<"][^>"]*[>"]', stripped) and 
            conditional_depth == 0 and not in_conditional):
            last_global_include_line = i
    
    # 如果找到了全局的include行，插入到最后一个之后
    if last_global_include_line >= 0:
        insert_line = last_global_include_line + 1
    else:
        # 策略2: 如果没有全局include，查找第一个条件编译块之前
        for i, line in enumerate(lines):
            stripped = line.strip()
            # 找到第一个条件编译指令或第一个非注释、非预处理的代码行
            if (re.match(r'^\s*#\s*if', stripped) or
                (stripped and 
                 not stripped.startswith('//') and 
                 not stripped.startswith('/*') and 
                 not stripped.startswith('#') and
                 not stripped.startswith('*') and
                 not stripped.startswith('*/') and
                 '{' not in stripped and '}' not in stripped)):
                insert_line = i
                break
    
    if insert_line == -1:
        # 如果都没找到，在文件头部注释和预处理指令之后插入
        for i, line in enumerate(lines):
            stripped = line.strip()
            if (stripped and 
                not stripped.startswith('/*') and 
                not stripped.startswith('*') and
                not stripped.startswith('//') and
                not stripped.startswith('#include') and
                not stripped.startswith('#define') and
                not re.match(r'^\s*/\*.*\*/', stripped)):
                insert_line = i
                break
        
        if insert_line == -1:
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
        # 现代C函数定义 - 直接有大括号
        r'(int\s+main\s*\([^)]*\)\s*{)',
        r'(void\s+main\s*\([^)]*\)\s*{)',
        r'(main\s*\([^)]*\)\s*{)',
        # 旧式C函数定义 - 参数声明在函数体前
        r'(int\s*\n\s*main\s*\([^)]*\)\s*\n[^{]*{)',
        r'(main\s*\([^)]*\)\s*\n[^{]*{)',
        # 更复杂的旧式C函数定义，如main.c中的情况
        r'(int\s*\n\s*main\s*\([^)]*\)\s*\n(?:\s*\w+\s+\w+;\s*\n)*\s*{)',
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

def inject_stdlib_include(content):
    """添加stdlib.h和time.h包含语句（用于rand()函数、free()和time()）"""
    modified_content = content
    
    # 需要包含的头文件
    required_includes = ['<stdlib.h>', '<time.h>']
    
    for include_header in required_includes:
        # 检查是否已经包含了该头文件
        header_name = include_header.strip('<>')
        if re.search(rf'#include\s*[<"]{header_name}[>"]', modified_content):
            print(f"{header_name} already included, skipping...")
            continue
        
        # 要注入的include语句
        injected_include = f'#include {include_header}'
        
        # 尝试找到合适的插入位置
        lines = modified_content.split('\n')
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
        
        # 直接插入头文件，不加多余的注释标记
        new_lines = lines[:insert_line] + [injected_include] + lines[insert_line:]
        modified_content = '\n'.join(new_lines)
    
    return modified_content

def inject_random_free(content):
    """将free()函数替换为概率触发的版本"""
    # 首先添加必要的include
    modified_content = inject_stdlib_include(content)
    
    # 使用更安全的替换策略：逐个替换而不是分行处理
    replacement_count = 0
    
    # 查找所有free()调用的模式，但要避免在注释和字符串中替换
    free_pattern = r'\bfree\s*\(\s*([^)]+)\s*\)\s*;'
    
    def replace_free_call(match):
        nonlocal replacement_count
        
        # 获取匹配的完整内容
        full_match = match.group(0)
        freed_var = match.group(1).strip()
        
        # 检查这个匹配是否在注释中
        match_start = match.start()
        
        # 向前查找，检查是否在/* */注释块中
        before_match = modified_content[:match_start]
        last_block_comment_start = before_match.rfind('/*')
        last_block_comment_end = before_match.rfind('*/')
        
        if last_block_comment_start > last_block_comment_end:
            # 在块注释中，不替换
            return full_match
        
        # 检查是否在行注释中
        last_newline = before_match.rfind('\n')
        line_content = before_match[last_newline+1:] if last_newline >= 0 else before_match
        if '//' in line_content:
            # 在行注释中，不替换
            return full_match
        
        # 检查是否在字符串中（简单检查）
        quote_count = line_content.count('"') % 2
        if quote_count == 1:
            # 可能在字符串中，不替换
            return full_match
        
        replacement_count += 1
        
        # 检测当前行的缩进
        if last_newline >= 0:
            current_line = modified_content[last_newline+1:match_start]
        else:
            current_line = modified_content[:match_start]
        
        indent = ""
        for char in current_line:
            if char in [' ', '\t']:
                indent += char
            else:
                break
        
        # customize the random free factor
        if args.n_factor:
            RANDOM_FREE_N_FACTOR = args.n_factor
            print(f"Using n factor: {RANDOM_FREE_N_FACTOR}")
        replacement = f'''/* RANDOM FREE INJECTION START */ if (!(rand() % {RANDOM_FREE_N_FACTOR} == 0)) free({freed_var}); /* RANDOM FREE INJECTION END */'''
        
        return replacement
    
    # 执行替换
    modified_content = re.sub(free_pattern, replace_free_call, modified_content)
    
    if replacement_count > 0:
        print(f"Replaced {replacement_count} free() calls with probabilistic versions")
    else:
        print("No free() calls found to replace")
    
    return modified_content

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Inject monitoring code or replace free() calls in test suites",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    
    parser.add_argument("base_dir", help="Base directory of the test suite")
    parser.add_argument("target", help="Target identifier (CWE number for Juliet, benchmark names for CPU2006)")
    parser.add_argument("--random-free", action="store_true", 
                       help="Replace free() calls with probabilistic versions (50%% chance)")
    parser.add_argument("--n-factor", type=int, default=RANDOM_FREE_N_FACTOR, help="N factor for random free injection (default: RANDOM_FREE_N_FACTOR)")
    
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
