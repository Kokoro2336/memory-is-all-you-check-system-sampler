#! /usr/bin/env python3
import argparse
import subprocess
import time
import os
import sys
import glob
import re
from datetime import datetime
import shutil

# --- Configuration Constants ---
PWD = os.path.dirname(os.path.abspath(__file__))
# Directory name for the Juliet Test Suite
JULIET_DIR = os.path.join(PWD, "juliet-test-suite-c")
# Top-level directory name for reports
REPORTS_DIR = os.path.join(PWD, "reports")
# Path to the 'time' command
TIME_CMD = "/usr/bin/time"


def print_info(message):
    """Prints an informational message with a timestamp and [INFO] prefix."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp} INFO] {message}")


def print_error(message):
    """Prints an error message with a timestamp and [ERROR] prefix."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp} ERROR] {message}", file=sys.stderr)


def run_command(command, log_file, cwd=None, time_verbose=True):
    """
    Executes a command, redirecting its stdout and stderr to a log file, and prints status messages.
    """
    full_command = command
    # If the 'time' command exists, prefix the command to measure performance
    if time_verbose and os.path.exists(TIME_CMD):
        full_command = [TIME_CMD, "-v"] + command

    print_info(f"Executing command: {' '.join(full_command)}")
    if cwd:
        print_info(f"Working directory: {os.path.abspath(cwd)}")
    print_info(f"Log file: {os.path.abspath(log_file)}")

    try:
        # Write both stdout and stderr to the same log file
        with open(log_file, "w") as f:
            subprocess.run(
                full_command,
                stdout=f,
                stderr=f,
                text=True,
                cwd=cwd,
                check=True,  # Raise an exception if the command returns a non-zero exit code
            )
        print_info("Command completed successfully.")
        return True
    except FileNotFoundError:
        print_error(
            f"Command not found: {full_command[0]}. Please ensure it is in your PATH."
        )
        return False
    except subprocess.CalledProcessError as e:
        print_error(
            f"Command failed with exit code {e.returncode}. See log for details: {log_file}"
        )
        return False
    except Exception as e:
        print_error(f"An unexpected error occurred: {e}")
        return False


def find_cwe_name(cwe_number):
    """Finds the full CWE directory name from a CWE number, e.g., 121 -> CWE121_Stack_Based_Buffer_Overflow"""
    print_info(f"Searching for full test case name for CWE{cwe_number}...")
    pattern = os.path.join(JULIET_DIR, "testcases", f"CWE{cwe_number}_*")
    matches = glob.glob(pattern)
    if not matches:
        print_error(
            f"Could not find a directory for CWE{cwe_number} in '{os.path.join(JULIET_DIR, 'testcases')}'."
        )
        return None
    if len(matches) > 1:
        print_info(f"Found multiple matches: {matches}. Using the first one.")

    cwe_name = os.path.basename(matches[0])
    print_info(f"Found CWE name: {cwe_name}")
    return cwe_name


def clean_cwe_files(cwe_number, cwe_name):
    """Removes all generated files and directories for a given CWE."""
    print_info(f"Targeting CWE{cwe_number} for cleanup.")

    # Helper to safely remove a path
    def _remove_path(path_to_remove):
        if not os.path.exists(path_to_remove) and not os.path.islink(path_to_remove):
            print_info(f"Path not found, skipping: {path_to_remove}")
            return
        try:
            if os.path.isdir(path_to_remove):
                print_info(f"Removing directory: {path_to_remove}")
                shutil.rmtree(path_to_remove)
            else:  # It's a file or a symlink
                print_info(f"Removing file: {path_to_remove}")
                os.remove(path_to_remove)
        except Exception as e:
            print_error(f"Failed to remove {path_to_remove}: {e}")

    # 1. Top-level report directory
    cwe_report_dir = os.path.join(REPORTS_DIR, f"CWE{cwe_number}")
    _remove_path(cwe_report_dir)

    # 2. Juliet bin and build directories
    juliet_bin_dir = os.path.join(JULIET_DIR, "bin", f"CWE{cwe_number}")
    _remove_path(juliet_bin_dir)
    juliet_build_dir = os.path.join(JULIET_DIR, "build", f"CWE{cwe_number}")
    _remove_path(juliet_build_dir)


def check_binaries_exist(cwe_number):
    """
    检查指定CWE的二进制文件是否已经存在
    返回 (exists, bin_dir, total_count) 元组
    """
    bin_dir = os.path.join(JULIET_DIR, "bin", f"CWE{cwe_number}")
    
    if not os.path.exists(bin_dir):
        return False, bin_dir, 0
    
    # 检查 good/ 和 bad/ 子目录中的可执行文件
    total_executables = 0
    for subdir in ["good", "bad"]:
        subdir_path = os.path.join(bin_dir, subdir)
        if os.path.exists(subdir_path):
            pattern = os.path.join(subdir_path, "*")
            found_files = glob.glob(pattern)
            executables = [f for f in found_files if os.path.isfile(f) and os.access(f, os.X_OK)]
            total_executables += len(executables)
    
    # 如果有可执行文件，认为编译已完成
    return total_executables > 0, bin_dir, total_executables


def should_skip_compilation(cwe_number, force_recompile):
    """
    判断是否应该跳过编译步骤
    """
    if force_recompile:
        print_info("--recompile-all flag detected, forcing recompilation")
        return False
    
    exists, bin_dir, count = check_binaries_exist(cwe_number)
    
    if exists:
        print_info(f"Found {count} existing executables in {bin_dir}")
        print_info("Binaries already exist, skipping compilation step")
        return True
    else:
        print_info(f"No existing binaries found in {bin_dir}")
        print_info("Proceeding with compilation")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Automates code injection, compilation and running of test suites (Juliet Test Suite and SPEC CPU2006).",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    
    # 测试集选择 (互斥组)
    test_group = parser.add_mutually_exclusive_group(required=True)
    test_group.add_argument(
        "--juliet",
        action="store_true",
        help="Run Juliet Test Suite with specified CWE number.",
    )
    test_group.add_argument(
        "--cpu2006",
        action="store_true",
        help="Run SPEC CPU2006 benchmarks.",
    )
    
    # 位置参数 - 使用通用名称，根据选择的测试集类型来解释
    parser.add_argument("targets", nargs='*', 
                       help="For --juliet: CWE number (required, e.g., 121). For --cpu2006: benchmark names (e.g., 401.bzip2, 435.gromacs).")
    
    # 通用参数
    parser.add_argument(
        "-c",
        "--clean",
        action="store_true",
        help="Clean all generated files for the specified test suite and exit.",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=os.cpu_count(),
        help="Number of parallel jobs to use.",
    )
    parser.add_argument(
        "--compile-only",
        action="store_true",
        help="Only compile the test cases, do not run them.",
    )
    parser.add_argument(
        "--recompile-all",
        action="store_true",
        help="Force recompilation of all test cases, even if binaries already exist.",
    )
    
    # Juliet 特定参数
    parser.add_argument(
        "--inject-code",
        action="store_true",
        help="Inject monitoring code into source files before compilation (supports both Juliet and CPU2006).",
    )
    parser.add_argument(
        "--injection-script",
        type=str,
        default="changes/injected_code.py",
        help="Path to the code injection script (default: changes/injected_code.py).",
    )
    parser.add_argument(
        "--random-free",
        action="store_true",
        help="Replace free() calls with probabilistic free() to introduce controlled memory leaks (50%% probability).",
    )
    parser.add_argument(
        "--n-factor",
        type=int,
        metavar="N",
        help="set the n factor for random free() calls (default: RANDOM_FREE_N_FACTOR). This is only used when --random-free is enabled.",
    )
    parser.add_argument(
        "--ahead",
        type=int,
        metavar="N",
        help="[Juliet] Only run the first N test programs (useful for debugging and quick testing).",
    )
    parser.add_argument(
        "--only-good",
        type=int,
        metavar="N",
        help="[Juliet] Only run the first N good test programs (ignores bad tests).",
    )
    parser.add_argument(
        "--only-bad",
        type=int,
        metavar="N",
        help="[Juliet] Only run the first N bad test programs (ignores good tests).",
    )
    
    # CPU2006 特定参数
    parser.add_argument(
        "--cpu2006-dir",
        default="cpu2006/cpu2006-1.2",
        help="[CPU2006] Path to CPU2006 installation directory (default: cpu2006/cpu2006-1.2).",
    )
    parser.add_argument(
        "--lang",
        choices=['C', 'F', 'CXX'],
        help="[CPU2006] Filter benchmarks by language (C, F=Fortran, CXX=C++).",
    )
    parser.add_argument(
        "--list-cpu2006",
        action="store_true",
        help="[CPU2006] List all available benchmarks and exit.",
    )
    parser.add_argument(
        "--all-cpu2006",
        action="store_true",
        help="[CPU2006] Target all available benchmarks.",
    )
    parser.add_argument(
        "-k",
        "--keep-going",
        action="store_true",
        help="Keep going and try to build as much as possible even if some targets fail.",
    )
    parser.add_argument(
        "--auto-check",
        action="store_true",
        help="[CPU2006] Automatically execute LSAN check.",
    )

    args = parser.parse_args()
    
    # 验证参数组合和解析targets
    if args.juliet:
        # 对于Juliet，需要一个CWE数字
        if not args.targets:
            parser.error("--juliet requires a CWE number to be specified")
        if len(args.targets) != 1:
            parser.error("--juliet requires exactly one CWE number")
        try:
            args.cwe = int(args.targets[0])
        except ValueError:
            parser.error(f"--juliet requires a valid CWE number, got: {args.targets[0]}")
    
    elif args.cpu2006:
        # 支持 -n benchmark 格式，例如: -4 456.hmmer -2 433.milc 456.hmmer
        expanded_benchmarks = []
        i = 0
        targets = args.targets
        while i < len(targets):
            if re.match(r"^-\d+$", targets[i]):
                count = int(targets[i][1:])
                i += 1
                if i < len(targets):
                    bench = targets[i]
                    expanded_benchmarks.extend([bench] * count)
                    i += 1
                else:
                    parser.error(f"Repeat count {targets[i-1]} specified without a benchmark name.")
            else:
                # No repeat count, run once
                expanded_benchmarks.append(targets[i])
                i += 1
        args.benchmarks = expanded_benchmarks
        if not args.benchmarks and not args.all_cpu2006 and not args.list_cpu2006:
            parser.error("--cpu2006 requires benchmark names, --all-cpu2006, or --list_cpu2006")
    
    # CPU2006 列表模式
    if args.list_cpu2006:
        print_info("Listing available SPEC CPU2006 benchmarks...")
        # 确定CPU2006目录和脚本路径
        if os.path.isabs(args.cpu2006_dir):
            cpu2006_dir = args.cpu2006_dir
        else:
            cpu2006_dir = os.path.join(PWD, args.cpu2006_dir)
        
        cpu2006_script = os.path.join(cpu2006_dir, "cpu2006.py")
        list_cmd = ["python3", cpu2006_script, "--list", "--cpu2006-dir", "."]
        subprocess.run(list_cmd, cwd=cpu2006_dir)
        sys.exit(0)
    
    # 根据测试集类型设置不同的处理逻辑
    if args.juliet:
        return run_juliet_tests(args)
    elif args.cpu2006:
        return run_cpu2006_tests(args)


def run_juliet_tests(args):
    """运行Juliet测试集"""
    if args.clean:
        print_info(f"--- Starting cleanup for CWE{args.cwe} ---")
        # We still need the cwe_name to find all related report files
        cwe_name = find_cwe_name(args.cwe)
        clean_cwe_files(args.cwe, cwe_name)
        print_info(f"--- Cleanup for CWE{args.cwe} completed. ---")
        sys.exit(0)

    # --- 1. Initialization and Path Checks ---
    if not os.path.isdir(JULIET_DIR):
        print_error(
            f"Juliet Test Suite directory '{JULIET_DIR}' not found. Please run this script from the correct parent directory."
        )
        sys.exit(1)

    cwe_name = find_cwe_name(args.cwe)
    if not cwe_name:
        sys.exit(1)

    cwe_report_dir = os.path.join(REPORTS_DIR, f"CWE{args.cwe}")
    os.makedirs(cwe_report_dir, exist_ok=True)
    
    # Display configuration info
    config_info = f"测试配置: Juliet CWE{args.cwe}"
    if args.ahead:
        config_info += f", 限制前{args.ahead}个程序"
    if args.only_good:
        config_info += f", 仅运行前{args.only_good}个good程序"
    if args.only_bad:
        config_info += f", 仅运行前{args.only_bad}个bad程序"
    if args.inject_code:
        config_info += f", 代码注入: 启用"
    if args.random_free:
        config_info += f", 随机free(): 启用"
    if args.compile_only:
        config_info += f", 仅编译模式"
    print_info(config_info)
    
    print_info(f"All logs will be saved in: {os.path.abspath(cwe_report_dir)}")

    # --- 2. Code Injection and Compilation ---
    # Step 0: Code Injection (if enabled)
    if args.inject_code or args.random_free:
        print("\n" + "=" * 20 + " Step 1: Injecting Monitoring Code " + "=" * 20)
        injection_script_path = args.injection_script
        
        # Check if injection script exists
        if not os.path.exists(injection_script_path):
            print_error(f"Injection script not found: {injection_script_path}")
            print_info("Skipping code injection...")
        else:
            inject_cmd = [
                "python3", 
                injection_script_path, 
                JULIET_DIR,  # base_dir
                str(args.cwe)  # cwe_number
            ]
            
            # Add --random-free flag if specified
            if args.random_free:
                inject_cmd.append("--random-free")
            
            success = run_command(
                inject_cmd,
                log_file=os.path.join(cwe_report_dir, "code_injection.log"),
                cwd=".",
                time_verbose=False,
            )
            
            if success:
                print_info("Code injection completed successfully.")
            else:
                print_error("Code injection failed. Check the log for details.")
                print_info("Continuing with compilation anyway...")
    
    # Step 2: Compile Test Cases
    print("\n" + "=" * 20 + " Step 2: Compiling Test Cases " + "=" * 20)
    
    # 检查是否应该跳过编译
    if should_skip_compilation(args.cwe, args.recompile_all):
        print_info("跳过编译步骤，使用现有的二进制文件")
    else:
        compile_cmd = [
            "python3",
            "juliet.py",
            str(args.cwe),
            "-g",               # generate makefiles
            "-m",               # make (compile)
            "--only-c-files",
            "--enable-lsan",    # Enable LeakSanitizer
            "-j",
            str(args.jobs),
        ]
        
        success = run_command(
            compile_cmd,
            log_file=os.path.join(cwe_report_dir, "compilation.log"),
            cwd=JULIET_DIR,
        )
        
        if not success:
            print_error("Compilation failed. Check the log for details.")
            sys.exit(1)
        
        print_info("Compilation completed successfully.")
    
    # Step 3: Run Test Cases (if not compile-only)
    if not args.compile_only:
        run_juliet_executables(args, cwe_report_dir)
    
    print("\n" + "=" * 20 + " Juliet Test Completed " + "=" * 20)
    print_info(f"Check logs in: '{os.path.abspath(cwe_report_dir)}'")
    
    if args.inject_code:
        print_info("监控代码已注入，程序运行时会向挂载的 target_processes 写入进程信息")
        print_info("请确保你的监控程序正在读取 target_processes 内存段")


def run_cpu2006_tests(args):
    """运行SPEC CPU2006测试集"""
    # CPU2006脚本现在在cpu2006-1.2目录下
    cpu2006_script = os.path.join(PWD, args.cpu2006_dir, "cpu2006.py")
    
    if not os.path.exists(cpu2006_script):
        print_error(f"CPU2006 script not found: {cpu2006_script}")
        sys.exit(1)
    
    # 确定CPU2006目录
    if os.path.isabs(args.cpu2006_dir):
        cpu2006_dir = args.cpu2006_dir
    else:
        cpu2006_dir = os.path.join(PWD, args.cpu2006_dir)
    
    if not os.path.exists(cpu2006_dir):
        print_error(f"CPU2006 directory not found: {cpu2006_dir}")
        sys.exit(1)
    
    # 确定目标benchmarks
    if args.all_cpu2006:
        target_benchmarks = []
        build_args = ["--all"]
        injection_target = "all"
    else:
        target_benchmarks = args.benchmarks
        build_args = target_benchmarks
        injection_target = ",".join(target_benchmarks) if target_benchmarks else ""
    
    # 设置报告目录
    if target_benchmarks:
        benchmark_names = "_".join([b.replace('.', '_') for b in target_benchmarks])
        report_dir = os.path.join(REPORTS_DIR, f"CPU2006_{benchmark_names}")
    else:
        report_dir = os.path.join(REPORTS_DIR, "CPU2006_all")
    
    os.makedirs(report_dir, exist_ok=True)
    
    # Display configuration info
    config_info = f"测试配置: SPEC CPU2006"
    if args.all_cpu2006:
        config_info += " (所有benchmarks)"
    else:
        config_info += f" ({', '.join(target_benchmarks)})"
    if args.lang:
        config_info += f", 语言过滤: {args.lang}"
    if args.inject_code:
        config_info += f", 代码注入: 启用"
    if args.random_free:
        config_info += f", 随机free(): 启用"
    if args.compile_only:
        config_info += f", 仅编译模式"
    print_info(config_info)
    
    print_info(f"All logs will be saved in: {os.path.abspath(report_dir)}")
    
    if args.clean:
        print_info("--- Starting CPU2006 cleanup ---")
        clean_cmd = ["python3", cpu2006_script, "--cpu2006-dir", ".", "-c"] + build_args
        success = run_command(
            clean_cmd,
            log_file=os.path.join(report_dir, "cleanup.log"),
            cwd=cpu2006_dir,
            time_verbose=False,
        )
        if success:
            print_info("--- CPU2006 cleanup completed ---")
        else:
            print_error("CPU2006 cleanup failed")
        sys.exit(0)
    
    # Step 0: Code Injection (if enabled)
    if args.inject_code or args.random_free:
        print("\n" + "=" * 20 + " Step 0: Injecting Monitoring Code " + "=" * 20)
        injection_script_path = args.injection_script
        if not os.path.exists(injection_script_path):
            print_error(f"Injection script not found: {injection_script_path}")
            print_info("Skipping code injection...")
        else:
            # Deduplicate benchmarks for injection
            unique_benchmarks = set(target_benchmarks)
            all_success = True

            for bench in unique_benchmarks:
                inject_cmd = [
                    "python3",
                    injection_script_path,
                    args.cpu2006_dir,
                    bench
                ]
                if args.random_free:
                    inject_cmd.append("--random-free")
                    if args.n_factor:
                        inject_cmd.append(f"--n-factor={args.n_factor}")
                log_file = os.path.join(report_dir, f"code_injection_{bench}.log")
                success = run_command(
                    inject_cmd,
                    log_file=log_file,
                    cwd=".",
                    time_verbose=False,
                )
                if success:
                    print_info(f"Code injection for {bench} completed successfully.")
                else:
                    print_error(f"Code injection for {bench} failed. Check the log for details.")
                    all_success = False
            if all_success:
                print_info("All code injections completed successfully.")
            else:
                print_error("Some code injections failed. Check logs for details.")
                print_info("Continuing with compilation anyway...")
    
    # Step 1: Generate Makefiles
    print("\n" + "=" * 20 + " Step 1: Generating Makefiles " + "=" * 20)
    
    generate_cmd = ["python3", cpu2006_script, "--cpu2006-dir", ".", "-g", "--enable-lsan"]
    if args.lang:
        generate_cmd.extend(["--lang", args.lang])
    if args.keep_going:
        generate_cmd.append("-k")
    generate_cmd.extend(build_args)
    
    success = run_command(
        generate_cmd,
        log_file=os.path.join(report_dir, "generate.log"),
        cwd=cpu2006_dir,
    )
    
    if not success:
        print_error("Makefile generation failed. Check the log for details.")
        sys.exit(1)
    
    print_info("Makefile generation completed successfully.")
    
    # Step 2: Compile Benchmarks
    print("\n" + "=" * 20 + " Step 2: Compiling Benchmarks " + "=" * 20)
    
    # Handle --recompile-all: clean first if forced recompilation
    if args.recompile_all:
        print_info("--recompile-all flag detected, cleaning existing build files first")
        clean_cmd = ["python3", cpu2006_script, "--cpu2006-dir", ".", "-c"]
        if args.lang:
            clean_cmd.extend(["--lang", args.lang])
        if args.keep_going:
            clean_cmd.append("-k")
        clean_cmd.extend(build_args)
        
        clean_success = run_command(
            clean_cmd,
            log_file=os.path.join(report_dir, "forced_cleanup.log"),
            cwd=cpu2006_dir,
            time_verbose=False,
        )
        
        if clean_success:
            print_info("Forced cleanup completed, proceeding with fresh compilation")
        else:
            print_info("Forced cleanup had issues, but proceeding with compilation anyway")
    
    compile_cmd = ["python3", cpu2006_script, "--cpu2006-dir", ".", "-m", "-j", str(args.jobs)]
    if args.lang:
        compile_cmd.extend(["--lang", args.lang])
    if args.keep_going:
        compile_cmd.append("-k")
    compile_cmd.extend(build_args)
    
    success = run_command(
        compile_cmd,
        log_file=os.path.join(report_dir, "compilation.log"),
        cwd=cpu2006_dir,
    )
    
    if not success:
        print_error("Compilation failed. Check the log for details.")
        sys.exit(1)
    
    print_info("Compilation completed successfully.")
    
    # Step 3: Install Benchmarks
    print("\n" + "=" * 20 + " Step 3: Installing Benchmarks " + "=" * 20)
    
    install_cmd = ["python3", cpu2006_script, "--cpu2006-dir", ".", "-i"]
    if args.lang:
        install_cmd.extend(["--lang", args.lang])
    if args.keep_going:
        install_cmd.append("-k")
    install_cmd.extend(build_args)
    
    success = run_command(
        install_cmd,
        log_file=os.path.join(report_dir, "installation.log"),
        cwd=cpu2006_dir,
    )
    
    if not success:
        print_error("Installation failed. Check the log for details.")
        sys.exit(1)
    
    print_info("Installation completed successfully.")
    
    # Step 4: Run Benchmarks (if not compile-only)
    if not args.compile_only:
        run_cpu2006_executables(args, report_dir)
    
    print("\n" + "=" * 20 + " CPU2006 Test Completed " + "=" * 20)
    print_info(f"Check logs in: '{os.path.abspath(report_dir)}'")


def run_juliet_executables(args, cwe_report_dir):
    """运行Juliet可执行文件"""
    print("\n" + "=" * 20 + " Step 3: Running Test Cases " + "=" * 20)
    
    # Find compiled executables
    bin_dir = os.path.join(JULIET_DIR, "bin", f"CWE{args.cwe}")
    if not os.path.exists(bin_dir):
        print_error(f"Binary directory not found: {bin_dir}")
        sys.exit(1)
    
    # Find all executables in both good/ and bad/ subdirectories
    good_executables = []
    bad_executables = []
    
    for subdir in ["good", "bad"]:
        subdir_path = os.path.join(bin_dir, subdir)
        if os.path.exists(subdir_path):
            pattern = os.path.join(subdir_path, "*")
            found_files = glob.glob(pattern)
            subdir_executables = [f for f in found_files if os.path.isfile(f) and os.access(f, os.X_OK)]
            
            if subdir == "good":
                good_executables = subdir_executables
                print_info(f"Found {len(subdir_executables)} executables in {subdir}/ directory")
            else:  # bad
                bad_executables = subdir_executables
                print_info(f"Found {len(subdir_executables)} executables in {subdir}/ directory")
    
    # Apply filtering based on arguments
    executables = []
    
    # Handle --only-good option
    if args.only_good and args.only_good > 0:
        if args.only_good < len(good_executables):
            good_executables = good_executables[:args.only_good]
            print_info(f"Using only first {args.only_good} good executables (out of {len(good_executables)} total)")
        else:
            print_info(f"Only-good limit ({args.only_good}) is greater than total good executables ({len(good_executables)}), using all good")
        executables = good_executables
        print_info(f"Running only good test cases: {len(executables)} executables")
    
    # Handle --only-bad option
    elif args.only_bad and args.only_bad > 0:
        if args.only_bad < len(bad_executables):
            bad_executables = bad_executables[:args.only_bad]
            print_info(f"Using only first {args.only_bad} bad executables (out of {len(bad_executables)} total)")
        else:
            print_info(f"Only-bad limit ({args.only_bad}) is greater than total bad executables ({len(bad_executables)}), using all bad")
        executables = bad_executables
        print_info(f"Running only bad test cases: {len(executables)} executables")
    
    # Default behavior: run both good and bad
    else:
        executables = good_executables + bad_executables
        
        # Apply legacy --ahead limit (for backward compatibility)
        if args.ahead and args.ahead > 0:
            total_executables = len(executables)
            if args.ahead < total_executables:
                executables = executables[:args.ahead]
                print_info(f"Limiting to first {args.ahead} executables (out of {total_executables} total)")
            else:
                print_info(f"Ahead limit ({args.ahead}) is greater than total executables ({total_executables}), running all")
        
        print_info(f"Running both good and bad test cases: {len(executables)} executables")
    
    if not executables:
        print_error(f"No executable files found or selected")
        sys.exit(1)
    
    # Run each executable
    for i, executable in enumerate(executables, 1):
        exe_name = os.path.basename(executable)
        # Determine if this is a good or bad test case
        exe_type = "good" if "/good/" in executable else "bad"
        print_info(f"Running executable {i}/{len(executables)}: {exe_name} ({exe_type})")
        
        run_cmd = ["sudo", executable]
        log_file = os.path.join(cwe_report_dir, f"run_{exe_type}_{exe_name}.log")
        # Set AUTO_CHECK env for all test cases
        env = os.environ.copy()
        if args.auto_check:
            env["AUTO_CHECK"] = "1"
        else:
            env["AUTO_CHECK"] = "0"
        try:
            with open(log_file, "w") as f:
                result = subprocess.run(
                    run_cmd,
                    stdout=f,
                    stderr=f,
                    cwd=os.path.dirname(executable),
                    env=env
                )
            if result.returncode == 0:
                print_info(f"✓ {exe_name} ({exe_type}) completed successfully")
            else:
                print_info(f"⚠ {exe_name} ({exe_type}) exited with code {result.returncode}")
                
        except Exception as e:
            print_error(f"✗ {exe_name} ({exe_type}) failed: {e}")
    
    print_info("Test execution completed.")


def run_cpu2006_executables(args, report_dir):
    """运行CPU2006可执行文件"""
    print("\n" + "=" * 20 + " Step 4: Running Benchmarks " + "=" * 20)
    
    # CPU2006的二进制文件位于cpu2006_dir/test_bin目录下
    if os.path.isabs(args.cpu2006_dir):
        cpu2006_dir = args.cpu2006_dir
    else:
        cpu2006_dir = os.path.join(PWD, args.cpu2006_dir)
    
    bin_dir = os.path.join(cpu2006_dir, "test_bin")
    if not os.path.exists(bin_dir):
        print_error(f"Binary directory not found: {bin_dir}")
        sys.exit(1)
    
    # Determine which benchmarks to run based on user specification
    if args.all_cpu2006:
        # Find all compiled benchmarks when --all-cpu2006 is specified
        benchmark_dirs = []
        for item in os.listdir(bin_dir):
            item_path = os.path.join(bin_dir, item)
            if os.path.isdir(item_path):
                benchmark_dirs.append(item)
        
        if not benchmark_dirs:
            print_error("No compiled benchmarks found")
            sys.exit(1)
        
        print_info(f"Running all compiled benchmarks: {', '.join(benchmark_dirs)}")
    else:
        # Only run the specifically requested benchmarks
        benchmark_dirs = []
        requested_benchmarks = args.benchmarks
        
        for benchmark in requested_benchmarks:
            # Handle both full names (e.g., "403.gcc") and short names (e.g., "gcc")
            # test_bin directories use short names like "gcc", "sjeng", etc.
            benchmark_dir = None
            
            # First try the exact name (for cases where user provides short name directly)
            exact_path = os.path.join(bin_dir, benchmark)
            if os.path.isdir(exact_path):
                benchmark_dir = benchmark
            else:
                # Try to extract short name from full benchmark name (e.g., "403.gcc" -> "gcc")
                if '.' in benchmark:
                    short_name = benchmark.split('.')[-1]  # Extract part after the last dot
                    short_path = os.path.join(bin_dir, short_name)
                    if os.path.isdir(short_path):
                        benchmark_dir = short_name
                
                # If still not found, try to find a matching directory
                if not benchmark_dir:
                    for item in os.listdir(bin_dir):
                        item_path = os.path.join(bin_dir, item)
                        if os.path.isdir(item_path):
                            # Check if the item matches the benchmark name or is contained in it
                            if (item == benchmark or 
                                benchmark.endswith(f'.{item}') or
                                item in benchmark):
                                benchmark_dir = item
                                break
            
            if benchmark_dir:
                benchmark_dirs.append(benchmark_dir)
                print_info(f"Found compiled benchmark: {benchmark} -> {benchmark_dir}")
            else:
                print_error(f"Requested benchmark '{benchmark}' not found in compiled binaries")
                print_info(f"Available compiled benchmarks in {bin_dir}:")
                available = [item for item in os.listdir(bin_dir) 
                           if os.path.isdir(os.path.join(bin_dir, item))]
                for available_benchmark in available:
                    print_info(f"  - {available_benchmark}")
                sys.exit(1)
        
        print_info(f"Running specified benchmark(s): {', '.join(benchmark_dirs)}")
    
    # Run each benchmark
    for i, benchmark_name in enumerate(benchmark_dirs, 1):
        benchmark_bin_dir = os.path.join(bin_dir, benchmark_name)
        
        # Look for executables in the benchmark directory
        executables = []
        for file in os.listdir(benchmark_bin_dir):
            file_path = os.path.join(benchmark_bin_dir, file)
            if os.path.isfile(file_path) and os.access(file_path, os.X_OK):
                executables.append(file_path)
        
        if not executables:
            print_info(f"⚠ No executables found in {benchmark_name}")
            continue
        
        print_info(f"Running benchmark {i}/{len(benchmark_dirs)}: {benchmark_name}")
        
        for executable in executables:
            exe_name = os.path.basename(executable)
            print_info(f"  Running executable: {exe_name}")
            
            # Special handling for 403.gcc (benchmark_name might be just "gcc"):
            # Use SPEC standard input files for compilation testing
            if benchmark_name == "gcc" and exe_name == "gcc":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "403.gcc" if benchmark_name == "gcc" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/cccp.in")
                train_input = os.path.join(bench_dir, "data/train/input/integrate.in")
                test_output = os.path.join(bench_dir, "data/test/output/cccp.s")
                train_output = os.path.join(bench_dir, "data/train/output/integrate.s")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_file_path = test_output
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_file_path = test_output
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using input file: {input_file_path}")
                print_info(f"  Expected output file: {output_file_path}")

                run_cmd = [executable, input_file_path, "-o", output_file_path]
                print_info(f"  GCC compilation command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_compile.log")

                # set auto check env
                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"
                env["LD_PRELOAD"] = "../../../../include/sampler.so"  # Ensure LeakSanitizer is enabled

                try:
                    with open(log_file, "w") as f:
                        result = subprocess.run(
                            run_cmd,
                            stdout=f,
                            stderr=f,
                            cwd=exe_dir,  # Run in executable's directory
                            timeout=30,
                            text=True,
                            env=env
                        )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} compilation completed successfully")
                        if os.path.exists(output_file_path):
                            print_info(f"  ✓ Output file created: {output_file_path}")
                        else:
                            print_info(f"  ⚠ Output file not found: {output_file_path}")
                    else:
                        print_info(f"  ⚠ {exe_name} compilation exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} compilation timed out after 30 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} compilation failed: {e}")
            
            # Special handling for 429.mcf (benchmark_name might be just "mcf"):
            # Use SPEC standard input files for mcf optimization testing
            elif benchmark_name == "mcf" and exe_name == "mcf":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "429.mcf" if benchmark_name == "mcf" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/inp.in")
                train_input = os.path.join(bench_dir, "data/train/input/inp.in")
                test_output = os.path.join(bench_dir, "data/test/output/inp.out")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_file_path = test_output
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_file_path = test_output
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using input file: {input_file_path}")
                print_info(f"  Expected output file: {output_file_path}")

                run_cmd = [executable, input_file_path]
                print_info(f"  MCF optimization command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_optimization.log")

                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"

                try:
                    with open(log_file, "w") as f:
                        with open(output_file_path, "w") as output_f:
                            result = subprocess.run(
                                run_cmd,
                                stdout=output_f,  # Redirect stdout to output file
                                stderr=f,        # Redirect stderr to log file
                                cwd=exe_dir,     # Run in executable's directory
                                timeout=60,      # MCF might need more time than GCC
                                text=True,
                                env=env
                            )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} optimization completed successfully")
                        if os.path.exists(output_file_path):
                            print_info(f"  ✓ Output file created: {output_file_path}")
                        else:
                            print_info(f"  ⚠ Output file not found: {output_file_path}")
                    else:
                        print_info(f"  ⚠ {exe_name} optimization exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} optimization timed out after 60 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} optimization failed: {e}")
            
            # Special handling for 458.sjeng (benchmark_name might be just "sjeng"):
            # Use SPEC standard input files for chess engine testing
            elif benchmark_name == "sjeng" and exe_name == "sjeng":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "458.sjeng" if benchmark_name == "sjeng" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/test.txt")
                train_input = os.path.join(bench_dir, "data/train/input/train.txt")
                test_output = os.path.join(bench_dir, "data/test/output/test.out")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_file_path = test_output
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_file_path = test_output
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using input file: {input_file_path}")
                print_info(f"  Expected output file: {output_file_path}")

                run_cmd = [executable, input_file_path]
                print_info(f"  Sjeng chess engine command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_chess.log")

                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"

                try:
                    with open(log_file, "w") as f:
                        result = subprocess.run(
                            run_cmd,
                            stdout=f,
                            stderr=f,
                            cwd=exe_dir,  # Run in executable's directory
                            timeout=45,   # Chess analysis might take some time
                            text=True,
                            env=env
                        )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} chess analysis completed successfully")
                        # Check if any output was generated (sjeng might generate analysis output)
                        if os.path.getsize(log_file) > 0:
                            print_info(f"  ✓ Analysis output generated in log file")
                        else:
                            print_info(f"  ⚠ No analysis output generated")
                    else:
                        print_info(f"  ⚠ {exe_name} chess analysis exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} chess analysis timed out after 45 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} chess analysis failed: {e}")
            
            # Special handling for 433.milc (benchmark_name might be just "milc"):
            # Use SPEC standard input files for lattice QCD simulation
            elif benchmark_name == "milc" and exe_name == "milc":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "433.milc" if benchmark_name == "milc" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/su3imp.in")
                train_input = os.path.join(bench_dir, "data/train/input/su3imp.in")
                test_output = os.path.join(bench_dir, "data/test/output/su3imp.out")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_file_path = test_output
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_file_path = test_output
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using input file: {input_file_path}")
                print_info(f"  Expected output file: {output_file_path}")

                run_cmd = [executable]
                print_info(f"  MILC lattice QCD command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_lattice.log")

                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"

                try:
                    with open(log_file, "w") as f:
                        with open(input_file_path, "r") as input_f:
                            result = subprocess.run(
                                run_cmd,
                                stdin=input_f,   # Redirect input file to stdin
                                stdout=f,        # Capture stdout to log file
                                stderr=f,        # Capture stderr to log file
                                cwd=exe_dir,     # Run in executable's directory
                                timeout=90,      # MILC simulation might take some time
                                text=True,
                                env=env
                            )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} lattice QCD simulation completed successfully")
                        # Check if meaningful output was generated
                        if os.path.getsize(log_file) > 100:  # More than just startup messages
                            print_info(f"  ✓ Simulation output generated in log file")
                        else:
                            print_info(f"  ⚠ Limited simulation output generated")
                    else:
                        print_info(f"  ⚠ {exe_name} simulation exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} simulation timed out after 90 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} simulation failed: {e}")
            
            # Special handling for 401.bzip2 (benchmark_name might be just "bzip2"):
            # Use SPEC standard input files for compression/decompression testing
            elif benchmark_name == "bzip2" and exe_name == "bzip2":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "401.bzip2" if benchmark_name == "bzip2" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_control = os.path.join(bench_dir, "data/test/input/control")
                train_control = os.path.join(bench_dir, "data/train/input/control")
                
                if os.path.exists(test_control):
                    control_file = test_control
                    input_dir = os.path.join(bench_dir, "data/test/input")
                elif os.path.exists(train_control):
                    control_file = train_control
                    input_dir = os.path.join(bench_dir, "data/train/input")
                else:
                    print_error(f"  No control file found for {full_benchmark_name}")
                    continue

                print_info(f"  Using control file: {control_file}")
                print_info(f"  Input directory: {input_dir}")

                # Read control file to get list of files to process
                try:
                    with open(control_file, 'r') as f:
                        control_lines = f.read().strip().split('\n')
                    
                    success_count = 0
                    total_files = len([line for line in control_lines if line.strip() and not line.strip().startswith('#')])
                    
                    for line in control_lines:
                        line = line.strip()
                        if not line or line.startswith('#'):
                            continue
                        
                        parts = line.split()
                        if len(parts) >= 2:
                            filename = parts[0]
                            size_mb = parts[1]
                            
                            # Copy input file to executable directory for processing
                            input_file = os.path.join(input_dir, filename)
                            local_input = os.path.join(exe_dir, filename)
                            
                            if not os.path.exists(input_file):
                                print_info(f"    ⚠ Input file not found: {input_file}")
                                continue
                            
                            # Copy input file to working directory
                            try:
                                import shutil
                                shutil.copy2(input_file, local_input)
                                print_info(f"    Copied {input_file} to {local_input}")
                            except Exception as e:
                                print_error(f"    ✗ Failed to copy input file: {e}")
                                continue
                            
                            # BZIP2 command: bzip2 filename size_mb
                            run_cmd = [executable, filename, size_mb]
                            print_info(f"    BZIP2 command: {' '.join(run_cmd)}")
                            
                            log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_{filename}_{size_mb}MB.log")

                            env = os.environ.copy()
                            if args.auto_check:
                                env["AUTO_CHECK"] = "1"
                            else:
                                env["AUTO_CHECK"] = "0"
                            
                            try:
                                with open(log_file, "w") as f:
                                    result = subprocess.run(
                                        run_cmd,
                                        stdout=f,
                                        stderr=f,
                                        cwd=exe_dir,  # Run in executable's directory
                                        timeout=120,  # Give more time for larger files
                                        text=True,
                                        env=env
                                    )
                                
                                if result.returncode == 0:
                                    print_info(f"    ✓ {filename} ({size_mb}MB) processed successfully")
                                    success_count += 1
                                    
                                    # Check if output file was created
                                    output_file = os.path.join(exe_dir, f"{filename}.out")
                                    if os.path.exists(output_file):
                                        print_info(f"    ✓ Output file created: {output_file}")
                                    else:
                                        print_info(f"    ℹ No output file created (data processed in memory)")
                                else:
                                    print_info(f"    ⚠ {filename} processing exited with code {result.returncode}")
                            except subprocess.TimeoutExpired:
                                print_info(f"    ⏰ {filename} processing timed out after 120 seconds")
                            except Exception as e:
                                print_error(f"    ✗ {filename} processing failed: {e}")
                            finally:
                                # Clean up local input file
                                if os.path.exists(local_input):
                                    try:
                                        os.remove(local_input)
                                    except:
                                        pass
                    
                    print_info(f"  BZIP2 processing summary: {success_count}/{total_files} files processed successfully")
                    
                except Exception as e:
                    print_error(f"  ✗ Failed to read control file {control_file}: {e}")
            
            # Special handling for 456.hmmer (benchmark_name might be just "hmmer"):
            # Use SPEC standard input files for HMM profile calibration testing
            elif benchmark_name == "hmmer" and exe_name == "hmmer":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "456.hmmer" if benchmark_name == "hmmer" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/bombesin.hmm")
                train_input = os.path.join(bench_dir, "data/train/input/leng100.hmm")
                test_output = os.path.join(bench_dir, "data/test/output/bombesin.out")
                train_output = os.path.join(bench_dir, "data/train/output/leng100.out")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_file_path = test_output
                    # Parameters for bombesin.hmm as defined in object.pm
                    hmm_params = "--fixed 0 --mean 325 --num 45000 --sd 200 --seed 0"
                    input_basename = "bombesin.hmm"
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_file_path = train_output
                    # Parameters for leng100.hmm as defined in object.pm
                    hmm_params = "--fixed 0 --mean 425 --num 85000 --sd 300 --seed 0"
                    input_basename = "leng100.hmm"
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using input file: {input_file_path}")
                print_info(f"  Expected output file: {output_file_path}")
                print_info(f"  HMM parameters: {hmm_params}")

                # Copy input file to executable directory for processing
                local_input = os.path.join(exe_dir, input_basename)
                try:
                    import shutil
                    shutil.copy2(input_file_path, local_input)
                    print_info(f"  Copied {input_file_path} to {local_input}")
                except Exception as e:
                    print_error(f"  ✗ Failed to copy input file: {e}")
                    continue

                # HMMER command format: hmmer [parameters] input_file
                run_cmd = [executable] + hmm_params.split() + [input_basename]
                print_info(f"  HMMER calibration command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_calibration.log")

                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"

                try:
                    with open(log_file, "w") as f:
                        result = subprocess.run(
                            run_cmd,
                            stdout=f,
                            stderr=f,
                            cwd=exe_dir,  # Run in executable's directory
                            timeout=180,  # HMMER calibration can take significant time
                            text=True,
                            env=env
                        )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} HMM calibration completed successfully")
                        
                        # Check if output file was created (hmmer usually creates output in current dir)
                        local_output = os.path.join(exe_dir, os.path.basename(output_file_path))
                        if os.path.exists(local_output):
                            print_info(f"  ✓ Output file created: {local_output}")
                        else:
                            # HMMER might modify the input file in place or create other outputs
                            print_info(f"  ℹ No standard output file found, checking for modified input or log output")
                            
                        # Check if the log file has meaningful content
                        if os.path.getsize(log_file) > 100:  # More than just startup messages
                            print_info(f"  ✓ HMM calibration output generated in log file")
                        else:
                            print_info(f"  ⚠ Limited calibration output generated")
                    else:
                        print_info(f"  ⚠ {exe_name} calibration exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} calibration timed out after 180 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} calibration failed: {e}")
                finally:
                    # Clean up local input file
                    if os.path.exists(local_input):
                        try:
                            os.remove(local_input)
                        except:
                            pass
            
            # Special handling for 464.h264ref (benchmark_name might be just "h264ref"):
            # Use SPEC standard input files for H.264 video encoding testing
            elif benchmark_name == "h264ref" and exe_name == "h264ref":
                exe_dir = os.path.dirname(executable)
                # Map the directory name to the full benchmark name
                full_benchmark_name = "464.h264ref" if benchmark_name == "h264ref" else benchmark_name
                bench_dir = os.path.join(cpu2006_dir, f"benchspec/CPU2006/{full_benchmark_name}")
                
                # Use test input by default, fallback to train input
                test_input = os.path.join(bench_dir, "data/test/input/foreman_test_encoder_baseline.cfg")
                train_input = os.path.join(bench_dir, "data/train/input/foreman_train_encoder_baseline.cfg")
                test_output_dir = os.path.join(bench_dir, "data/test/output")
                train_output_dir = os.path.join(bench_dir, "data/train/output")
                
                if os.path.exists(test_input):
                    input_file_path = test_input
                    output_dir = test_output_dir
                    config_type = "test"
                elif os.path.exists(train_input):
                    input_file_path = train_input
                    output_dir = train_output_dir
                    config_type = "train"
                else:
                    print_error(f"  No standard input files found for {full_benchmark_name}")
                    continue

                print_info(f"  Using config file: {input_file_path}")
                print_info(f"  Output directory: {output_dir}")

                # Copy config file to executable directory for processing
                config_basename = os.path.basename(input_file_path)
                local_config = os.path.join(exe_dir, config_basename)
                try:
                    import shutil
                    shutil.copy2(input_file_path, local_config)
                    print_info(f"  Copied {input_file_path} to {local_config}")
                except Exception as e:
                    print_error(f"  ✗ Failed to copy config file: {e}")
                    continue

                # H264ref command format: lencod -f config_file
                run_cmd = [executable, "-f", config_basename]
                print_info(f"  H264ref encoding command: {' '.join(run_cmd)}")

                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}_encoding.log")

                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"

                try:
                    with open(log_file, "w") as f:
                        result = subprocess.run(
                            run_cmd,
                            stdout=f,
                            stderr=f,
                            cwd=exe_dir,  # Run in executable's directory
                            timeout=300,  # H.264 encoding can take significant time
                            text=True,
                            env=env
                        )

                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} H.264 encoding completed successfully")
                        
                        # Check if output files were created (H.264 encoder creates .264 and .yuv files)
                        output_files = [f for f in os.listdir(exe_dir) if f.endswith(('.264', '.yuv', '.txt'))]
                        if output_files:
                            print_info(f"  ✓ Output files created: {', '.join(output_files)}")
                        else:
                            print_info(f"  ℹ No standard output files found, checking log for encoding results")
                            
                        # Check if the log file has meaningful content
                        if os.path.getsize(log_file) > 100:
                            print_info(f"  ✓ Encoding log has content, check {log_file} for details")
                        else:
                            print_info(f"  ⚠ Encoding log is empty or very small")
                    else:
                        print_info(f"  ⚠ {exe_name} encoding exited with code {result.returncode}")
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} encoding timed out after 300 seconds")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} encoding failed: {e}")
                finally:
                    # Clean up local config file
                    if os.path.exists(local_config):
                        try:
                            os.remove(local_config)
                        except:
                            pass
            
            else:
                # Standard execution for other benchmarks
                run_cmd = ["sudo", executable]
                log_file = os.path.join(report_dir, f"run_{benchmark_name}_{exe_name}.log")
                
                # set auto check env
                env = os.environ.copy()
                if args.auto_check:
                    env["AUTO_CHECK"] = "1"
                else:
                    env["AUTO_CHECK"] = "0"
                
                try:
                    with open(log_file, "w") as f:
                        # For CPU2006 benchmarks, especially compilers like GCC,
                        # we just want to test if they start up properly and initialize our monitoring code
                        # Use a short timeout to avoid hanging on interactive programs
                        result = subprocess.run(
                            run_cmd,
                            stdout=f,
                            stderr=f,
                            cwd=benchmark_bin_dir,
                            timeout=10,  # Short 10 second timeout for quick initialization test
                            input="",    # Provide empty input to avoid hanging on stdin
                            text=True,
                            env=env
                        )
                    
                    if result.returncode == 0:
                        print_info(f"  ✓ {exe_name} completed successfully")
                    else:
                        print_info(f"  ⚠ {exe_name} exited with code {result.returncode} (this may be expected for compilers without input)")
                        
                except subprocess.TimeoutExpired:
                    print_info(f"  ⏰ {exe_name} timed out after 10 seconds (monitoring code should have been initialized)")
                except Exception as e:
                    print_error(f"  ✗ {exe_name} failed: {e}")
    
    print_info("Benchmark execution completed.")


if __name__ == "__main__":
    main()
