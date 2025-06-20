import argparse
import os
import subprocess
import re
from tqdm import tqdm


def analyze_miayc_output(ir_dir, miayc_extra_args):
    ir_files = []
    for root, _, files in os.walk(ir_dir):
        for file in files:
            if file.endswith(".ll"):
                ir_files.append(os.path.join(root, file))

    if not ir_files:
        print(f"Error: No .ll files found in directory '{ir_dir}'.")
        return
    tp = 0  # True Positives: bad file, error reported
    fp = 0  # False Positives: good file, error reported
    tn = 0  # True Negatives: good file, no error reported
    fn = 0  # False Negatives: bad file, no error reported
    fp_files = []
    fn_files = []

    print(f"Found {len(ir_files)} IR files, starting analysis...")
    if miayc_extra_args:
        print(f"Passing extra arguments to miayc: {' '.join(miayc_extra_args)}")

    # Use tqdm to create a progress bar
    for file_path in tqdm(ir_files, desc="Analyzing files"):
        is_bad_file = "-bad.ll" in os.path.basename(file_path)

        # Base command
        command = ["/home/qiuy/2025OS-proj248/static/miayc", file_path, "-r"]
        # Add any extra arguments for miayc
        command.extend(miayc_extra_args)
        try:
            # Execute miayc command and capture output
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=60,  # Set a 60-second timeout
            )
            output = result.stdout
            # Use regex to parse "Total Errors"
            match = re.search(r"Total Errors\s*:\s*(\d+)", output)
            errors_found = False
            if match:
                error_count = int(match.group(1))
                if error_count > 0:
                    errors_found = True
            # Classify based on filename and analysis result
            if is_bad_file:
                if errors_found:
                    tp += 1
                else:
                    fn += 1
                    fn_files.append(os.path.relpath(file_path, ir_dir))
            else:  # It's a good file
                if errors_found:
                    fp += 1
                    fp_files.append(os.path.relpath(file_path, ir_dir))
                else:
                    tn += 1
        except FileNotFoundError:
            print(
                "\nError: 'miayc' command not found. Please ensure it is installed and in your PATH."
            )
            return
        except subprocess.TimeoutExpired:
            print(f"\nWarning: Analysis timed out for file {file_path}.")
            # Timeouts can be counted as FN or ignored as needed
            if is_bad_file:
                fn += 1
                fn_files.append(f"{os.path.relpath(file_path, ir_dir)} (timeout)")
        except Exception as e:
            print(f"\nAn unknown error occurred while processing file {file_path}: {e}")

    # --- Calculate and print the report ---
    total_files = len(ir_files)
    total_positives = tp + fn
    total_negatives = tn + fp

    print("\n--- MI-AYC Analysis Evaluation Report ---")
    print(f"\nTotal files analyzed: {total_files}")
    print(f"  - 'bad' files (should report errors): {total_positives}")
    print(f"  - 'good' files (should not report errors): {total_negatives}")

    print("\n--- Confusion Matrix ---")
    print(f"True Positives (TP): {tp:4d} (Correctly identified 'bad' files)")
    print(
        f"False Positives (FP): {fp:4d} (Incorrectly identified 'good' files as 'bad')"
    )
    print(f"True Negatives (TN): {tn:4d} (Correctly ignored 'good' files)")
    print(f"False Negatives (FN): {fn:4d} (Failed to identify 'bad' files)")

    # Calculate performance metrics
    accuracy = (tp + tn) / total_files if total_files > 0 else 0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1_score = (
        2 * (precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0
    )

    print("\n--- Performance Metrics ---")
    print(f"Accuracy:  {accuracy:.2%}")
    print(f"Precision: {precision:.2%}")
    print(f"Recall:    {recall:.2%}")
    print(f"F1-Score:  {f1_score:.4f}")

    if fp_files:
        print("\n--- False Positive (FP) Files ---")
        for f in sorted(fp_files):
            print(f"  - {f}")

    if fn_files:
        print("\n--- False Negative (FN) Files ---")
        for f in sorted(fn_files):
            print(f"  - {f}")


def main():
    parser = argparse.ArgumentParser(
        description="Run the miayc analyzer and evaluate its accuracy on a set of IR files. "
        "Any unknown arguments will be passed directly to the miayc executable."
    )
    parser.add_argument(
        "ir_dir",
        help="Root directory containing the LLVM IR (.ll) files.",
    )

    # Parse known arguments, and collect the rest into a list
    args, miayc_extra_args = parser.parse_known_args()

    if not os.path.isdir(args.ir_dir):
        print(f"Error: The provided path '{args.ir_dir}' is not a valid directory.")
        return

    analyze_miayc_output(args.ir_dir, miayc_extra_args)


if __name__ == "__main__":
    main()
