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
        description="Automates code injection, compilation and running of Juliet Test Suite.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("cwe", type=int, help="The CWE number to test (e.g., 121).")
    parser.add_argument(
        "-c",
        "--clean",
        action="store_true",
        help="Clean all generated files for the specified CWE and exit.",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=os.cpu_count(),
        help="Number of parallel jobs to use.",
    )
    parser.add_argument(
        "--inject-code",
        action="store_true",
        help="Inject monitoring code into C files before compilation.",
    )
    parser.add_argument(
        "--injection-script",
        type=str,
        default="changes/injected_code.py",
        help="Path to the code injection script (default: changes/injected_code.py).",
    )
    parser.add_argument(
        "--compile-only",
        action="store_true",
        help="Only compile the test cases, do not run them.",
    )
    parser.add_argument(
        "--recompile-all",
        action="store_true",
        help="Force recompilation of all C test cases (.c files only, ignoring .cpp), even if binaries already exist.",
    )
    parser.add_argument(
        "--ahead",
        type=int,
        metavar="N",
        help="Only run the first N test programs (useful for debugging and quick testing).",
    )
    parser.add_argument(
        "--only-good",
        type=int,
        metavar="N",
        help="Only run the first N good test programs (ignores bad tests).",
    )
    parser.add_argument(
        "--only-bad",
        type=int,
        metavar="N",
        help="Only run the first N bad test programs (ignores good tests).",
    )

    args = parser.parse_args()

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
    config_info = f"测试配置: CWE{args.cwe}"
    if args.ahead:
        config_info += f", 限制前{args.ahead}个程序"
    if args.only_good:
        config_info += f", 仅运行前{args.only_good}个good程序"
    if args.only_bad:
        config_info += f", 仅运行前{args.only_bad}个bad程序"
    if args.inject_code:
        config_info += f", 代码注入: 启用"
    if args.compile_only:
        config_info += f", 仅编译模式"
    print_info(config_info)
    
    print_info(f"All logs will be saved in: {os.path.abspath(cwe_report_dir)}")

    # --- 2. Code Injection and Compilation ---
    # Step 0: Code Injection (if enabled)
    if args.inject_code:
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
            
            # Run with timeout to prevent hanging
            try:
                with open(log_file, "w") as f:
                    result = subprocess.run(
                        run_cmd,
                        stdout=f,
                        stderr=f,
                        timeout=30,  # 30 seconds timeout
                        cwd=os.path.dirname(executable)
                    )
                
                if result.returncode == 0:
                    print_info(f"✓ {exe_name} ({exe_type}) completed successfully")
                else:
                    print_info(f"⚠ {exe_name} ({exe_type}) exited with code {result.returncode}")
                    
            except subprocess.TimeoutExpired:
                print_info(f"⏰ {exe_name} ({exe_type}) timed out (30s)")
            except Exception as e:
                print_error(f"✗ {exe_name} ({exe_type}) failed: {e}")
        
        print_info("Test execution completed.")
    
    print("\n" + "=" * 20 + " All tasks completed " + "=" * 20)
    print_info(f"Check logs in: '{os.path.abspath(cwe_report_dir)}'")
    
    if args.inject_code:
        print_info("监控代码已注入，程序运行时会向挂载的 target_processes 写入进程信息")
        print_info("请确保你的监控程序正在读取 target_processes 内存段")


if __name__ == "__main__":
    main()
