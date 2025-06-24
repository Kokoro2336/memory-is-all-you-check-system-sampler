import argparse
import os
import subprocess
import re
from tqdm import tqdm
import concurrent.futures
import sys


def parse_report_for_rerun(report_path):
    """
    解析一个旧的报告文件，提取出所有 FP 和 FN 文件的相对路径。
    """
    files_to_rerun = []
    in_fp_section = False
    in_fn_section = False
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line == "--- False Positive (FP) Files ---":
                    in_fp_section = True
                    in_fn_section = False
                    continue
                if line == "--- False Negative (FN) Files ---":
                    in_fn_section = True
                    in_fp_section = False
                    continue
                # 如果我们进入了下一个报告部分，就停止解析
                if line.startswith("---") and (in_fp_section or in_fn_section):
                    in_fp_section = False
                    in_fn_section = False

                if (in_fp_section or in_fn_section) and line.startswith("- "):
                    # 提取文件路径，例如："- path/to/file.ll (timeout)" -> "path/to/file.ll"
                    file_path = line[2:].split(" (")[0].strip()
                    if file_path:
                        files_to_rerun.append(file_path)
    except FileNotFoundError:
        print(f"Error: Report file for rerun not found at {report_path}")
        return None
    return files_to_rerun


def analyze_single_file(file_path, miayc_extra_args, ir_dir):
    """
    Worker function to analyze a single IR file.
    This function is executed by each thread in the pool.
    It returns a tuple indicating the result type and relevant data.
    """
    is_bad_file = "-bad.ll" in os.path.basename(file_path)
    relative_path = os.path.relpath(file_path, ir_dir)

    command = ["/home/qiuy/2025OS-proj248/static/miayc", file_path, "-r"]
    command.extend(miayc_extra_args)

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = result.stdout
        match = re.search(r"Total Errors\s*:\s*(\d+)", output)
        errors_found = match and int(match.group(1)) > 0

        if is_bad_file:
            return ("TP", relative_path) if errors_found else ("FN", relative_path)
        else:  # It's a good file
            return ("FP", relative_path) if errors_found else ("TN", relative_path)

    except subprocess.TimeoutExpired:
        return ("TIMEOUT", relative_path)
    except Exception as e:
        return ("ERROR", (relative_path, str(e)))


def analyze_miayc_output(ir_dir, miayc_extra_args, max_workers, rerun_report_path=None):
    """
    Analyzes .ll files in a directory using a thread pool.
    Can either scan the whole directory or rerun based on a previous report.
    """
    if rerun_report_path:
        print(f"--- Rerun Mode: Analyzing FP/FN from {rerun_report_path} ---")
        relative_paths = parse_report_for_rerun(rerun_report_path)
        if relative_paths is None:
            return

        all_files = [os.path.join(ir_dir, p) for p in relative_paths]
        # 确保文件仍然存在
        ir_files = [f for f in all_files if os.path.exists(f)]

        if len(ir_files) != len(all_files):
            print(
                f"Warning: {len(all_files) - len(ir_files)} files from the report could not be found in {ir_dir} and were skipped."
            )
    else:
        print("--- Full Scan Mode ---")
        ir_files = [
            os.path.join(root, file)
            for root, _, files in os.walk(ir_dir)
            for file in files
            if file.endswith(".ll")
        ]

    if not ir_files:
        print(f"Error: No .ll files to analyze were found.")
        return

    tp, fp, tn, fn = 0, 0, 0, 0
    fp_files, fn_files, error_files, timeout_files = [], [], [], []

    print(
        f"Found {len(ir_files)} IR files to analyze, starting with up to {max_workers} threads..."
    )
    if miayc_extra_args:
        print(f"Passing extra arguments to miayc: {' '.join(miayc_extra_args)}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_file = {
            executor.submit(analyze_single_file, f, miayc_extra_args, ir_dir): f
            for f in ir_files
        }

        pbar = tqdm(
            concurrent.futures.as_completed(future_to_file),
            total=len(ir_files),
            desc="Analyzing files",
            position=0,
            disable=not sys.stdout.isatty(),
        )
        pbar.set_postfix(TP=0, FP=0, TN=0, FN=0)

        for future in pbar:
            try:
                result_type, data = future.result()
                if result_type == "TP":
                    tp += 1
                elif result_type == "FN":
                    fn += 1
                    fn_files.append(data)
                elif result_type == "FP":
                    fp += 1
                    fp_files.append(data)
                elif result_type == "TN":
                    tn += 1
                elif result_type == "TIMEOUT":
                    if "-bad.ll" in os.path.basename(future_to_file[future]):
                        fn += 1
                        fn_files.append(f"{data} (timeout)")
                    timeout_files.append(data)
                elif result_type == "ERROR":
                    error_files.append(data)

                pbar.set_postfix(TP=tp, FP=fp, TN=tn, FN=fn)

            except Exception as e:
                print(f"\nA task generated an unexpected exception: {e}")

    # --- 报告部分保持不变 ---
    total_files = len(ir_files)
    total_positives = tp + fn
    total_negatives = tn + fp

    print("\n--- MI-AYC Analysis Evaluation Report ---")
    print(f"\nTotal files analyzed: {total_files}")
    if total_positives > 0:
        print(f"  - 'bad' files (should report errors): {total_positives}")
    if total_negatives > 0:
        print(f"  - 'good' files (should not report errors): {total_negatives}")

    print("\n--- Confusion Matrix ---")
    print(f"  - True Positives (TP): {tp:4d} (Correctly identified 'bad' files)")
    print(
        f"  - False Positives (FP): {fp:4d} (Incorrectly identified 'good' files as 'bad')"
    )
    print(f"  - True Negatives (TN): {tn:4d} (Correctly ignored 'good' files)")
    print(f"  - False Negatives (FN): {fn:4d} (Failed to identify 'bad' files)")

    accuracy = (tp + tn) / total_files if total_files > 0 else 0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1_score = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    print("\n--- Performance Metrics ---")
    print(f"  - Accuracy:  {accuracy:.2%}")
    print(f"  - Precision: {precision:.2%}")
    print(f"  - Recall:    {recall:.2%}")
    print(f"  - F1-Score:  {f1_score:.4f}")

    if fp_files:
        print("\n--- False Positive (FP) Files ---")
        for f in sorted(fp_files):
            print(f"  - {f}")

    if fn_files:
        print("\n--- False Negative (FN) Files ---")
        for f in sorted(fn_files):
            print(f"  - {f}")

    if error_files:
        print("\n--- Files with Processing Errors ---")
        for path, err in sorted(error_files):
            print(f"  - {path}: {err}")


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
