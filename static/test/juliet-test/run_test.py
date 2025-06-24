#! /usr/bin/env python3
import argparse
import subprocess
import os
import sys
import glob
import re
from datetime import datetime
import shutil

# --- Configuration Constants ---
# Directory name for the Juliet Test Suite
JULIET_DIR = "juliet-test-suite-c"
# Top-level directory name for reports
REPORTS_DIR = "reports"
# Path to the 'time' command
TIME_CMD = "/usr/bin/time"
# Paths to analysis scripts
MIYAC_ANALYSIS_SCRIPT = "./analysis_miayc_report.py"
CPPCHECK_ANALYSIS_SCRIPT = "./analysis_cpp_check_report.py"
CSA_ANALYSIS_SCRIPT = "./analysis_csa_report.py"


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


def find_latest_csa_report_path(csa_base_dir):
    """Finds the path to the latest index.html file in a CSA report directory."""
    print_info(f"Searching for the latest CSA report in: {csa_base_dir}")
    if not os.path.isdir(csa_base_dir):
        print_info("CSA report directory does not exist, skipping analysis.")
        return None

    # Find all subdirectories matching the 'YYYY-MM-DD-...' format
    report_dirs = [
        d
        for d in os.listdir(csa_base_dir)
        if os.path.isdir(os.path.join(csa_base_dir, d))
        and re.match(r"\d{4}-\d{2}-\d{2}-.*", d)
    ]

    if not report_dirs:
        print_info(f"No CSA report subdirectories found in {csa_base_dir}.")
        return None

    # Sorting directory names alphabetically also sorts them by date
    latest_dir = sorted(report_dirs)[-1]
    report_path = os.path.join(csa_base_dir, latest_dir, "index.html")

    if os.path.exists(report_path):
        print_info(f"Found latest CSA report: {report_path}")
        return report_path
    else:
        print_error(
            f"Found CSA report directory '{latest_dir}', but it is missing the index.html file."
        )
        return None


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

    # 3. Cppcheck and CSA reports (require cwe_name)
    if cwe_name:
        cppcheck_xml_path = os.path.join(
            JULIET_DIR, "reports", "cppcheck", f"{cwe_name}.xml"
        )
        _remove_path(cppcheck_xml_path)

        csa_report_dir = os.path.join(JULIET_DIR, "reports", "csa", cwe_name)
        _remove_path(csa_report_dir)
    else:
        print_info(
            "CWE name not found, cannot clean Cppcheck/CSA specific reports by name."
        )


def main():
    parser = argparse.ArgumentParser(
        description="Automates the testing and analysis workflow for MIAYC, Cppcheck, and CSA on the Juliet Test Suite.",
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
        "-r",
        "--restart",
        action="store_true",
        help="Clean the Juliet build directory before each generation step.",
    )
    parser.add_argument(
        "--miayc-errors",
        nargs="+",
        required=False,
        help="The -e arguments to pass to analysis_miayc_report.py (e.g., HeapOverflow).",
    )
    parser.add_argument(
        "--cppcheck-errors",
        nargs="+",
        required=False,
        help="The -e arguments to pass to analysis_cpp_check_report.py (e.g., arrayIndexOutOfBounds).",
    )
    parser.add_argument(
        "--csa-bug-types",
        nargs="+",
        required=False,
        help="The --bug-type arguments to pass to analysis_csa_report.py (e.g., 'Out-of-bound access').",
    )
    parser.add_argument(
        "--skip-generation",
        action="store_true",
        help="Skip all file generation steps and proceed directly to analysis.",
    )
    parser.add_argument(
        "--skip-miayc",
        action="store_true",
        help="Skip the MIAYC analysis step.",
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
    print_info(f"All reports will be saved in: {os.path.abspath(cwe_report_dir)}")

    ir_dir = os.path.join(JULIET_DIR, "bin", f"CWE{args.cwe}", "ir")

    # --- 2. Run File Generation (Skippable) ---
    if not args.skip_generation:
        clean_cmd = ["./juliet.py", str(args.cwe), "-c"]

        print("\n" + "=" * 20 + " Step 1/4: Running Cppcheck " + "=" * 20)
        if args.restart:
            print_info("Cleaning before Cppcheck generation...")
            run_command(
                clean_cmd,
                log_file=os.path.join(cwe_report_dir, "/dev/null"),
                cwd=JULIET_DIR,
                time_verbose=False,
            )

        cmd = [
            "./juliet.py",
            str(args.cwe),
            "-g",
            "--only-c-files",
            "--run-cppcheck",
            "-j",
            str(args.jobs),
        ]
        run_command(
            cmd,
            log_file=os.path.join(cwe_report_dir, "cppcheck_generation.log"),
            cwd=JULIET_DIR,
        )

        print("\n" + "=" * 20 + " Step 2/4: Running CSA " + "=" * 20)
        if args.restart:
            print_info("Cleaning before CSA generation...")
            run_command(
                clean_cmd,
                log_file=os.path.join(cwe_report_dir, "/dev/null"),
                cwd=JULIET_DIR,
                time_verbose=False,
            )

        cmd = [
            "./juliet.py",
            str(args.cwe),
            "--only-c-files",
            "-g",
            "--run-csa",
            "--csa-all-checkers",
            "-m",
            "-j",
            str(args.jobs),
        ]
        run_command(
            cmd,
            log_file=os.path.join(cwe_report_dir, "csa_generation.log"),
            cwd=JULIET_DIR,
        )

        print("\n" + "=" * 20 + " Step 3/4: Generating IR Files " + "=" * 20)
        if args.restart:
            print_info("Cleaning before IR generation...")
            run_command(
                clean_cmd,
                log_file=os.path.join(cwe_report_dir, "/dev/null"),
                cwd=JULIET_DIR,
                time_verbose=False,
            )

        cmd = [
            "./juliet.py",
            str(args.cwe),
            "--only-c-files",
            "--ir-only",
            "-g",
            "-j",
            str(args.jobs),
            "-m",
        ]
        # This command's output is redirected to /dev/null in the original, so we just log success/failure
        run_command(
            cmd,
            log_file=os.path.join(cwe_report_dir, "/dev/null"),
            cwd=JULIET_DIR,
            time_verbose=False,
        )
    else:
        print_info("Skipping all file generation steps.")

    # --- 3. Run Analysis ---
    print("\n" + "=" * 20 + " Step 4/4: Running Analysis Scripts " + "=" * 20)

    # Analyze MIAYC
    print_info("--- Starting MIAYC Analysis ---")
    if not args.skip_miayc:
        for level in [1, 2, 3]:
            cmd = (
                ["python3", MIYAC_ANALYSIS_SCRIPT, "-j", str(args.jobs), ir_dir, "-e"]
                + args.miayc_errors
                + ["-l", str(level)]
            )
            run_command(
                cmd,
                log_file=os.path.join(
                    cwe_report_dir, f"miayc_analysis_l{level}.output"
                ),
            )

    # Analyze Cppcheck
    print_info("\n--- Starting Cppcheck Analysis ---")
    cppcheck_xml_path = os.path.join(
        JULIET_DIR, "reports", "cppcheck", f"{cwe_name}.xml"
    )
    if os.path.exists(cppcheck_xml_path):
        cmd = [
            "python3",
            CPPCHECK_ANALYSIS_SCRIPT,
            cppcheck_xml_path,
            os.path.join(JULIET_DIR, "testcases", cwe_name),
            ir_dir,
            "-e",
        ] + args.cppcheck_errors
        run_command(
            cmd,
            log_file=os.path.join(cwe_report_dir, "cppcheck_analysis.output"),
            time_verbose=False,
        )
    else:
        print_error(
            f"Cppcheck report file not found: {cppcheck_xml_path}. Skipping analysis."
        )

    # Analyze CSA
    print_info("\n--- Starting CSA Analysis ---")
    csa_base_dir = os.path.join(JULIET_DIR, "reports", "csa", cwe_name)
    csa_html_file = find_latest_csa_report_path(csa_base_dir)
    if csa_html_file:
        cmd = [
            "python3",
            CSA_ANALYSIS_SCRIPT,
            csa_html_file,
            ir_dir,
            "--bug-types",
        ] + args.csa_bug_types
        run_command(
            cmd,
            log_file=os.path.join(cwe_report_dir, "csa_analysis.output"),
            time_verbose=False,
        )
    else:
        print_info("CSA report not found. Skipping analysis.")

    print("\n" + "=" * 20 + " All tasks completed " + "=" * 20)
    print_info(
        f"Please check the output reports in: '{os.path.abspath(cwe_report_dir)}'"
    )


if __name__ == "__main__":
    main()
