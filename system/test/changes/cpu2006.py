#!/usr/bin/env python3

import sys, os, re, argparse, shutil, subprocess, pathlib, glob


root_dir = str(pathlib.Path(__file__).parent.resolve())


def cpu2006_print(string):
    print("========== " + string + " ==========")


def clean(benchmark_path):
    """清理指定benchmark的构建文件"""
    try:
        build_dir = os.path.join(benchmark_path, "build")
        exe_dir = os.path.join(benchmark_path, "exe")
        run_dir = os.path.join(benchmark_path, "run")
        
        for dir_path in [build_dir, exe_dir, run_dir]:
            if os.path.exists(dir_path):
                shutil.rmtree(dir_path)
        
        # 清理src目录下的编译产物
        src_dir = os.path.join(benchmark_path, "src")
        if os.path.exists(src_dir):
            for pattern in ["*.o", "*.a", "*.so", "Makefile.bak"]:
                for f in glob.glob(os.path.join(src_dir, pattern)):
                    os.remove(f)
    except OSError as e:
        print(f"Warning: Failed to clean some files: {e}")


def generate_makefile(benchmark_path, output_dir, enable_lsan=False):
    """为指定的benchmark生成Makefile"""
    src_dir = os.path.join(benchmark_path, "src")
    spec_dir = os.path.join(benchmark_path, "Spec")
    object_pm = os.path.join(spec_dir, "object.pm")
    
    if not os.path.exists(object_pm):
        print(f"Error: object.pm not found in {spec_dir}")
        return False
    
    # 解析object.pm文件
    benchmark_info = parse_object_pm(object_pm)
    if not benchmark_info:
        return False
    
    # 创建输出目录 - 使用test_bin作为根目录
    benchmark_output_dir = os.path.join(output_dir, benchmark_info['benchname'])
    os.makedirs(benchmark_output_dir, exist_ok=True)
    
    # 生成Makefile
    makefile_path = os.path.join(src_dir, "Makefile.miayc")
    generate_custom_makefile(
        makefile_path, 
        benchmark_info, 
        benchmark_output_dir,
        enable_lsan
    )
    
    return True


def parse_object_pm(object_pm_path):
    """解析object.pm文件，提取编译信息"""
    benchmark_info = {}
    
    try:
        with open(object_pm_path, 'r') as f:
            content = f.read()
        
        # 提取基本信息
        benchnum_match = re.search(r"\$benchnum\s*=\s*['\"](\d+)['\"]", content)
        benchname_match = re.search(r"\$benchname\s*=\s*['\"]([^'\"]+)['\"]", content)
        exename_match = re.search(r"\$exename\s*=\s*['\"]([^'\"]+)['\"]", content)
        benchlang_match = re.search(r"\$benchlang\s*=\s*['\"]([^'\"]+)['\"]", content)
        
        if not all([benchnum_match, benchname_match, exename_match]):
            print(f"Error: Failed to parse essential information from {object_pm_path}")
            return None
        
        benchmark_info['benchnum'] = benchnum_match.group(1)
        benchmark_info['benchname'] = benchname_match.group(1)
        benchmark_info['exename'] = exename_match.group(1)
        benchmark_info['benchlang'] = benchlang_match.group(1) if benchlang_match else 'C'
        
        # 提取源文件列表 - 支持多种格式
        # 格式1: @sources=qw(...)
        sources_match = re.search(r"@sources\s*=\s*qw\((.*?)\)", content, re.DOTALL)
        if not sources_match:
            # 格式2: @sources = (qw(...))
            sources_match = re.search(r"@sources\s*=\s*\(\s*qw\((.*?)\)\s*\)", content, re.DOTALL)
        
        if sources_match:
            sources_text = sources_match.group(1)
            # 移除注释和空白，提取文件名
            sources_list = []
            for line in sources_text.split('\n'):
                line = re.sub(r'#.*', '', line)  # 移除注释
                words = line.split()
                sources_list.extend(words)
            benchmark_info['sources'] = sources_list
        else:
            print(f"Warning: No sources found in {object_pm_path}")
            benchmark_info['sources'] = []
        
        return benchmark_info
        
    except Exception as e:
        print(f"Error parsing {object_pm_path}: {e}")
        return None


def generate_custom_makefile(makefile_path, benchmark_info, output_dir, enable_lsan=False):
    """生成自定义Makefile"""
    
    # 添加include路径（相对于编译目录的路径）
    include_path = "../../../../../../include"
    
    # 确定编译器和标志
    if 'F' in benchmark_info['benchlang']:
        # Fortran benchmark
        cc = "gfortran"
        cflags = f"-O2 -g -fno-strict-aliasing -I. -I{include_path} -DSPEC_CPU"
    elif 'C++' in benchmark_info['benchlang'] or 'CXX' in benchmark_info['benchlang']:
        # C++ benchmark
        cc = "g++"
        cflags = f"-O2 -g -fno-strict-aliasing -std=c++98 -I. -I{include_path} -DSPEC_CPU"
    else:
        # C benchmark
        cc = "gcc"
        # 401.bzip2 需要使用 C89 标准
        if benchmark_info['benchnum'] == '401':
            cflags = f"-O2 -g -fno-strict-aliasing -std=c89 -I. -I{include_path} -DSPEC_CPU"
        # 403.gcc 需要特殊的编译标志来解决兼容性问题
        elif benchmark_info['benchnum'] == '403':
            # Correct flags for SPEC CPU2006 403.gcc
            cflags = f"-O1 -g -fno-strict-aliasing -std=gnu89 -I. -I{include_path} -DSPEC_CPU"
            # Portability flags from SPEC documentation
            cflags += " -DHOST_WORDS_BIG_ENDIAN=0"
            cflags += " -DSPEC_CPU_LINUX"
            cflags += " -DPOSIX"
            cflags += " -DSPEC_CPU_HAVE_BOOL"
            cflags += " -DSPEC_CPU_NEED_ALLOCA_H"
            # Mandatory flag
            cflags += " -I."
            # Other recommended flags
            cflags += " -Wno-implicit-function-declaration -Wno-return-type"
            cflags += " -Wno-format -Wno-unused-variable -Wno-unused-but-set-variable"
            cflags += " -fno-builtin -fno-aggressive-loop-optimizations"
        else:
            cflags = f"-O2 -g -fno-strict-aliasing -std=c99 -I. -I{include_path} -DSPEC_CPU"
    
    # 为454.calculix添加SPOOLES目录到include路径
    if benchmark_info['benchnum'] == '454':
        cflags += " -ISPOOLES"
    
    # 添加LeakSanitizer支持
    if enable_lsan:
        cflags += " -fsanitize=leak"
        ldflags = "-fsanitize=leak -lbpf"
    else:
        ldflags = "-lbpf"
    
    # 为需要数学库的benchmark添加-lm链接选项
    # 433.milc需要数学库和特殊编译标志
    if benchmark_info['benchnum'] == '433':
        ldflags += " -lm"
        cflags += " -I. -DFN -DFAST -DCONGRAD_TMP_VECTORS -DDSLASH_TMP_LINKS"
    # 456.hmmer需要数学库
    if benchmark_info['benchnum'] == '456':
        ldflags += " -lm"
    # 464.h264ref需要数学库  
    if benchmark_info['benchnum'] == '464':
        ldflags += " -lm"
    
    # 添加sampler.c到源文件列表
    sampler_source = f"{include_path}/sampler.c"
    benchmark_info['sources'].append(sampler_source)
    
    # 生成目标文件列表
    objects = []
    for src in benchmark_info['sources']:
        if src.endswith(('.c', '.C')):
            # 对于带路径的文件，只取文件名部分生成.o文件
            obj_name = os.path.basename(src).replace('.c', '.o').replace('.C', '.o')
            objects.append(obj_name)
        elif src.endswith(('.f', '.F', '.f90', '.F90')):
            obj_name = os.path.basename(src).replace('.f', '.o').replace('.F', '.o').replace('.f90', '.o').replace('.F90', '.o')
            objects.append(obj_name)
        elif src.endswith(('.cpp', '.cxx', '.cc')):
            obj_name = os.path.basename(src).replace('.cpp', '.o').replace('.cxx', '.o').replace('.cc', '.o')
            objects.append(obj_name)
    
    makefile_content = f"""# Auto-generated Makefile for {benchmark_info['benchname']} ({benchmark_info['benchnum']})
# Generated by cpu2006.py

CC = {cc}
CFLAGS = {cflags}
LDFLAGS = {ldflags}
TARGET = {benchmark_info['exename']}
OUTPUT_DIR = {output_dir}
SOURCES = {' '.join(benchmark_info['sources'])}
OBJECTS = {' '.join(objects)}

.PHONY: all clean install

all: $(TARGET)

$(TARGET): $(OBJECTS)
\t$(CC) $(CFLAGS) -o $(TARGET) $(OBJECTS) $(LDFLAGS)

%.o: %.c
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.C
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.cpp
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.cxx
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.cc
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.f
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.F
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.f90
\t$(CC) $(CFLAGS) -c $< -o $@

%.o: %.F90
\t$(CC) $(CFLAGS) -c $< -o $@

# Special rule for sampler.c with full path
sampler.o: {include_path}/sampler.c
\t$(CC) $(CFLAGS) -D_BPF_SAMPLER_INTERNAL_ -c $< -o $@

install: $(TARGET)
\tmkdir -p $(OUTPUT_DIR)
\tcp $(TARGET) $(OUTPUT_DIR)/

clean:
\trm -f $(OBJECTS) $(TARGET)

# Debug info
info:
\t@echo "Benchmark: {benchmark_info['benchname']} ({benchmark_info['benchnum']})"
\t@echo "Language: {benchmark_info['benchlang']}"
\t@echo "Executable: {benchmark_info['exename']}"
\t@echo "Sources: $(SOURCES)"
\t@echo "Objects: $(OBJECTS)"
\t@echo "Output Directory: $(OUTPUT_DIR)"
"""
    
    with open(makefile_path, 'w') as f:
        f.write(makefile_content)
    
    print(f"Generated Makefile: {makefile_path}")


def make(benchmark_path, keep_going, jobs=16):
    """编译指定的benchmark"""
    src_dir = os.path.join(benchmark_path, "src")
    makefile_path = os.path.join(src_dir, "Makefile.miayc")
    
    if not os.path.exists(makefile_path):
        print(f"Error: Makefile not found: {makefile_path}")
        return False
    
    make_cmd = ["make", f"-j{jobs}", "-f", "Makefile.miayc"]
    if keep_going:
        make_cmd.append("-k")
    
    try:
        retcode = subprocess.run(make_cmd, cwd=src_dir).returncode
        if retcode != 0 and not keep_going:
            cpu2006_print(f"error making {benchmark_path} - stopping")
            return False
        return True
    except Exception as e:
        print(f"Error during compilation: {e}")
        return False


def install_benchmark(benchmark_path, output_dir):
    """安装编译好的benchmark到输出目录"""
    src_dir = os.path.join(benchmark_path, "src")
    makefile_path = os.path.join(src_dir, "Makefile.miayc")
    
    if not os.path.exists(makefile_path):
        print(f"Error: Makefile not found: {makefile_path}")
        return False
    
    try:
        retcode = subprocess.run(
            ["make", "-f", "Makefile.miayc", "install"], 
            cwd=src_dir
        ).returncode
        return retcode == 0
    except Exception as e:
        print(f"Error during installation: {e}")
        return False


def get_available_benchmarks(cpu2006_dir):
    """获取所有可用的benchmark列表"""
    benchspec_dir = os.path.join(cpu2006_dir, "benchspec", "CPU2006")
    if not os.path.exists(benchspec_dir):
        return []
    
    benchmarks = []
    for item in os.listdir(benchspec_dir):
        if re.match(r'^\d+\.', item):
            benchmark_path = os.path.join(benchspec_dir, item)
            if os.path.isdir(benchmark_path):
                benchmarks.append(item)
    
    return sorted(benchmarks)


def filter_benchmarks_by_language(benchmarks, cpu2006_dir, lang_filter):
    """根据语言过滤benchmark"""
    if not lang_filter:
        return benchmarks
    
    filtered = []
    benchspec_dir = os.path.join(cpu2006_dir, "benchspec", "CPU2006")
    
    for benchmark in benchmarks:
        benchmark_path = os.path.join(benchspec_dir, benchmark)
        object_pm = os.path.join(benchmark_path, "Spec", "object.pm")
        
        if os.path.exists(object_pm):
            info = parse_object_pm(object_pm)
            if info and lang_filter.upper() in info['benchlang'].upper():
                filtered.append(benchmark)
    
    return filtered


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="build SPEC CPU2006 benchmarks with optional LeakSanitizer support")
    parser.add_argument("benchmarks", metavar="benchmark", type=str, nargs="*", 
                       help="benchmark names to target (e.g., 401.bzip2, 435.gromacs)")
    parser.add_argument("-c", "--clean", action="store_true", 
                       help="clean all build files for the targeted benchmarks")
    parser.add_argument("-g", "--generate", action="store_true", 
                       help="generate Makefiles for the targeted benchmarks")
    parser.add_argument("-m", "--make", action="store_true", 
                       help="build benchmarks for the targeted benchmarks")
    parser.add_argument("-i", "--install", action="store_true", 
                       help="install compiled benchmarks to output directory")
    parser.add_argument("-a", "--all", action="store_true", 
                       help="target all available benchmarks")
    parser.add_argument("-k", "--keep-going", action="store_true", 
                       help="keep going in case of build failures")
    parser.add_argument("-o", "--output-dir", action="store", default="test_bin", 
                       help="specify the output directory relative to this script (default: test_bin)")
    parser.add_argument("-j", "--jobs", type=int, default=16, 
                       help="number of parallel jobs to use for compilation (default: 16)")
    parser.add_argument("--enable-lsan", action="store_true", 
                       help="enable LeakSanitizer (fsanitize=leak) for memory leak detection")
    parser.add_argument("--lang", choices=['C', 'F', 'CXX'], 
                       help="filter benchmarks by language (C, F=Fortran, CXX=C++)")
    parser.add_argument("--list", action="store_true", 
                       help="list all available benchmarks and exit")
    parser.add_argument("--cpu2006-dir", default="cpu2006/cpu2006-1.2", 
                       help="path to CPU2006 installation directory (default: cpu2006/cpu2006-1.2)")
    
    args = parser.parse_args()
    
    # 确定CPU2006目录
    cpu2006_dir = os.path.abspath(args.cpu2006_dir)

    
    benchspec_dir = os.path.join(cpu2006_dir, "benchspec", "CPU2006")
    
    if not os.path.exists(benchspec_dir):
        cpu2006_print(f"CPU2006 benchspec directory not found: {benchspec_dir}")
        sys.exit(1)
    
    # 获取可用的benchmarks
    available_benchmarks = get_available_benchmarks(cpu2006_dir)
    
    if args.list:
        cpu2006_print("Available SPEC CPU2006 Benchmarks:")
        for benchmark in available_benchmarks:
            benchmark_path = os.path.join(benchspec_dir, benchmark)
            object_pm = os.path.join(benchmark_path, "Spec", "object.pm")
            if os.path.exists(object_pm):
                info = parse_object_pm(object_pm)
                if info:
                    print(f"  {benchmark} ({info['benchlang']}) - {info['exename']}")
                else:
                    print(f"  {benchmark} (unknown)")
            else:
                print(f"  {benchmark} (no spec info)")
        sys.exit(0)
    
    # 确定目标benchmarks
    if args.all:
        target_benchmarks = available_benchmarks
    else:
        target_benchmarks = args.benchmarks
    
    # 语言过滤
    if args.lang:
        target_benchmarks = filter_benchmarks_by_language(target_benchmarks, cpu2006_dir, args.lang)
    
    if not target_benchmarks:
        cpu2006_print("No benchmarks specified or found")
        sys.exit(1)
    
    # 验证benchmarks存在
    valid_benchmarks = []
    for benchmark in target_benchmarks:
        benchmark_path = os.path.join(benchspec_dir, benchmark)
        if os.path.exists(benchmark_path):
            valid_benchmarks.append(benchmark)
        else:
            print(f"Warning: Benchmark not found: {benchmark}")
    
    if not valid_benchmarks:
        cpu2006_print("No valid benchmarks found")
        sys.exit(1)
    
    cpu2006_print(f"Processing {len(valid_benchmarks)} benchmark(s)")
    
    # 设置输出目录
    if os.path.isabs(args.output_dir):
        output_dir = args.output_dir
    else:
        # 输出目录应该相对于CPU2006目录，而不是脚本目录
        output_dir = os.path.join(cpu2006_dir, args.output_dir)
    
    # 处理每个benchmark
    for benchmark in valid_benchmarks:
        benchmark_path = os.path.join(benchspec_dir, benchmark)
        
        if args.clean:
            cpu2006_print(f"cleaning {benchmark}")
            clean(benchmark_path)
        
        if args.generate:
            cpu2006_print(f"generating {benchmark}")
            if not generate_makefile(benchmark_path, output_dir, args.enable_lsan):
                if not args.keep_going:
                    sys.exit(1)
        
        if args.make:
            cpu2006_print(f"making {benchmark}")
            if not make(benchmark_path, args.keep_going, args.jobs):
                if not args.keep_going:
                    sys.exit(1)
        
        if args.install:
            cpu2006_print(f"installing {benchmark}")
            if not install_benchmark(benchmark_path, output_dir):
                if not args.keep_going:
                    sys.exit(1)
    
    cpu2006_print("CPU2006 processing completed")
