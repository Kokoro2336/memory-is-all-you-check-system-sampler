#!/usr/bin/env python3

import os
import sys
import shutil
import pathlib
import subprocess
import argparse
import multiprocessing
import re

root_dir = str(pathlib.Path(__file__).parent)


def juliet_print(string):
    print("========== " + string + " ==========")


def clean(path, cwe, output_dir_name, all):
    # 1. 清理测试用例目录下的 build 目录
    build_dir = os.path.join(path, "build")
    if os.path.exists(build_dir):
        juliet_print(f"Cleaning build directory in {path}")
        shutil.rmtree(build_dir)

    # 2. 清理测试用例目录下的符号链接
    link_cmake_file = os.path.join(path, "CMakeLists.txt")
    if os.path.lexists(link_cmake_file):
        juliet_print(f"Cleaning symlink in {path}")
        os.remove(link_cmake_file)

    # 3. (新增) 清理 bin 目录中对应的输出文件
    if all:
        cwe_output_dir = os.path.join(root_dir, output_dir_name, cwe)
        if os.path.exists(cwe_output_dir):
            juliet_print(f"Cleaning output artifacts in {cwe_output_dir}")
            shutil.rmtree(cwe_output_dir)


def generate(path, output_dir, keep_going, ir_only, only_c_files):
    source_cmake_file = os.path.join(root_dir, "CMakeLists.txt")
    link_cmake_file = os.path.join(path, "CMakeLists.txt")
    if os.path.lexists(link_cmake_file):
        os.remove(link_cmake_file)
    relative_source_path = os.path.relpath(source_cmake_file, start=path)
    os.symlink(relative_source_path, link_cmake_file)

    build_dir = os.path.join(path, "build")
    os.makedirs(build_dir, exist_ok=True)

    cmake_command = [
        "cmake",
        "-DCMAKE_C_COMPILER=clang",
        "-DCMAKE_CXX_COMPILER=clang++",
        "-DOUTPUT_DIR:STRING=" + output_dir,
        "..",
    ]
    if ir_only:
        cmake_command.append("-DGENERATE_IR_ONLY=ON")
    if only_c_files:
        cmake_command.append("-DONLY_C_FILES=ON")

    retcode = subprocess.Popen(cmake_command, cwd=build_dir).wait()
    if retcode != 0 and not keep_going:
        juliet_print("error generating " + path + " - stopping")
        exit()


def make(path, keep_going, jobs):
    build_dir = os.path.join(path, "build")
    if not os.path.exists(build_dir):
        juliet_print(f"Build directory not found for {path}, skipping make.")
        return

    make_command = ["make", f"-j{jobs}"]
    if keep_going:
        make_command.append("-k")

    retcode = subprocess.Popen(make_command, cwd=build_dir).wait()
    if retcode != 0 and not keep_going:
        juliet_print("error making " + path + " - stopping")
        exit()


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
        csa_command.extend(["-enable-checker", "alpha.security,security"])
    elif memory_only:
        juliet_print("CSA: Focusing on specific memory safety checkers")
        csa_command.extend(
            [
                "-enable-checker",
                "unix.Malloc",
                "-enable-checker",
                "alpha.security.ArrayBoundV2",
            ]
        )
    else:
        juliet_print("CSA: Using default checkers")

    csa_command.extend(["make", f"-j{jobs}", "-k"])

    proc = subprocess.Popen(
        csa_command, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    stdout, stderr = proc.communicate()

    juliet_print(
        f"Clang Static Analyzer finished for {cwe_name}. Reports are in {report_dir}"
    )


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
        "-j 8",
        ".",
    ]

    with open(report_file, "w") as f_out:
        proc = subprocess.Popen(
            cppcheck_command, cwd=path, stdout=subprocess.PIPE, stderr=f_out
        )
        proc.communicate()

    juliet_print(f"Cppcheck finished for {cwe_name}. Report is at {report_file}")


def run(CWE, output_dir, timeout):
    run_script = os.path.join(root_dir, output_dir, "juliet-run.sh")
    if os.path.exists(run_script):
        subprocess.Popen([run_script, str(CWE), timeout]).wait()
    else:
        juliet_print(f"juliet-run.sh not found, skipping run for CWE{CWE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build, run, and analyze Juliet test cases."
    )
    parser.add_argument(
        "CWEs",
        metavar="CWE",
        type=int,
        nargs="*",
        help="Specific CWE numbers to target.",
    )
    parser.add_argument(
        "-a", "--all", action="store_true", help="Target all available CWEs."
    )
    parser.add_argument(
        "-c", "--clean", action="store_true", help="Clean all build files"
    )
    parser.add_argument(
        "-C",
        "--clean_all",
        action="store_true",
        help="Clean all build files and output artifacts.",
    )
    parser.add_argument(
        "-g", "--generate", action="store_true", help="Generate Makefiles using CMake."
    )
    parser.add_argument(
        "-m",
        "--make",
        action="store_true",
        help="Build executables or generate IR. This is ignored if --run-csa is used.",
    )
    parser.add_argument(
        "-r", "--run", action="store_true", help="Run the compiled test cases."
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=multiprocessing.cpu_count(),
        help="Number of parallel jobs for make.",
    )
    parser.add_argument(
        "-k",
        "--keep-going",
        action="store_true",
        help="Keep going in case of build failures.",
    )
    parser.add_argument(
        "-o", "--output-dir", default="bin", help="Specify the output directory."
    )
    parser.add_argument(
        "-t", "--run-timeout", default="0.01", help="Specify the test run timeout."
    )
    parser.add_argument(
        "--ir-only",
        action="store_true",
        help="Only generate LLVM IR, do not build executables.",
    )
    parser.add_argument(
        "--run-csa",
        action="store_true",
        help="Build and analyze with Clang Static Analyzer.",
    )
    parser.add_argument(
        "--run-cppcheck",
        action="store_true",
        help="Run Cppcheck on source files (independent of build).",
    )
    parser.add_argument(
        "--memory-only",
        action="store_true",
        help="Focus static analysis on memory-related errors.",
    )
    parser.add_argument(
        "--csa-all-checkers",
        action="store_true",
        help="Enable all available CSA checkers (including experimental).",
    )
    parser.add_argument(
        "--only-c-files",
        action="store_true",
        help="Compile only C source files, ignoring .cpp files.",
    )
    args = parser.parse_args()

    output_dir = os.path.abspath(os.path.join(root_dir, args.output_dir))
    testcases_dir = os.path.join(root_dir, "testcases")

    if not os.path.exists(testcases_dir):
        juliet_print("no testcases directory")
        exit()

    testcases_to_run = []
    if args.all:
        testcases_to_run = [
            d
            for d in os.listdir(testcases_dir)
            if os.path.isdir(os.path.join(testcases_dir, d)) and d.startswith("CWE")
        ]
    elif args.CWEs:
        for cwe_num in args.CWEs:
            cwe_dir = next(
                (
                    d
                    for d in os.listdir(testcases_dir)
                    if d.startswith(f"CWE{cwe_num}_")
                ),
                None,
            )
            if cwe_dir:
                testcases_to_run.append(cwe_dir)
            else:
                juliet_print(f"Warning: No directory found for CWE{cwe_num}")

    for testcase in sorted(testcases_to_run):
        path = os.path.join(testcases_dir, testcase)

        if args.clean:
            # 只清除构建目录和符号链接，不清除输出目录
            clean(path, f"{testcase.split('_')[0]}", args.output_dir, False)
        if args.clean_all:
            # 清除构建目录、符号链接和输出目录
            clean(path, f"{testcase.split('_')[0]}", args.output_dir, True)

        if args.generate:
            juliet_print(f"generating {path}")
            generate(
                path, args.output_dir, args.keep_going, args.ir_only, args.only_c_files
            )

        if args.run_csa:
            if args.ir_only:
                juliet_print(
                    "Cannot run Clang Static Analyzer in --ir-only mode. It requires a full build."
                )
            else:
                run_csa(
                    path, testcase, args.jobs, args.memory_only, args.csa_all_checkers
                )
        elif args.make:
            juliet_print(f"making {path}")
            make(path, args.keep_going, args.jobs)

        if args.run:
            if args.ir_only:
                juliet_print("Cannot run tests in --ir-only mode. Skipping.")
            else:
                cwe_num_match = re.search(r"CWE(\d+)", testcase)
                if cwe_num_match:
                    juliet_print(f"running {path}")
                    run(cwe_num_match.group(1), args.output_dir, str(args.run_timeout))

        if args.run_cppcheck:
            run_cppcheck(path, testcase, args.memory_only)
