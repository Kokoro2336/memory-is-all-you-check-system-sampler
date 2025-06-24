#!/usr/bin/env python3
import argparse
import os
import sys
from bs4 import BeautifulSoup


def count_ir_files(ir_dir):
    """Counts the total number of files in a directory and divides it for good/bad baselines."""
    print(f"\nCounting baseline files from {ir_dir}...")
    try:
        # Recursively count all files using os.walk
        file_count = sum(len(files) for _, _, files in os.walk(ir_dir))

        if file_count == 0:
            print(
                f"Warning: No files found in directory {ir_dir}. Baselines will be 0."
            )
            return 0, 0

        # As per requirement, good and bad cases are split evenly.
        total_bad = file_count // 2
        total_good = file_count // 2

        print(f"Counting complete: Found {file_count} total files.")
        return total_good, total_bad

    except FileNotFoundError:
        print(f"Error: Baseline directory not found: {ir_dir}")
        return 0, 0


def validate_csa_report(html_file, ir_dir, bug_types):
    """
    Parses a CSA HTML report, filters for specific bug types, and calculates metrics.
    """
    bug_types_set = set(bug_types)
    bug_types_str = ", ".join(f"'{bt}'" for bt in bug_types)
    print(f"Analyzing CSA report for bug types: {bug_types_str}")

    try:
        with open(html_file, "r", encoding="utf-8") as f:
            soup = BeautifulSoup(f, "lxml")
    except FileNotFoundError:
        print(f"Error: HTML report file not found: {html_file}", file=sys.stderr)
        return
    except Exception as e:
        print(f"Error parsing HTML file: {e}", file=sys.stderr)
        return

    # Use sets to track unique reported functions to avoid double counting.
    tp_functions = set()
    fp_functions = set()

    reports_table = soup.find("table", id="reports_table")
    if not reports_table or not reports_table.tbody:
        print(
            "Error: Could not find the reports table in the HTML file.", file=sys.stderr
        )
        return

    for row in reports_table.tbody.find_all("tr"):
        cols = row.find_all("td")
        if len(cols) < 4:
            continue

        # Extract data from columns based on the CSA report structure
        reported_bug_type = cols[1].get_text(strip=True)

        # Filter for the specific bug types we are interested in
        get = False
        for bug_type in bug_types_set:
            if bug_type in reported_bug_type:
                get = True
                break
        if not get:
            continue

        file_path = cols[2].get_text(strip=True)
        function_name = cols[3].get_text(strip=True)

        func_id = (file_path, function_name)
        is_bad_function = "_bad" in function_name
        is_good_function = "good" in function_name and not is_bad_function

        if is_bad_function:
            tp_functions.add(func_id)  # Add to set, handles duplicates automatically
        elif is_good_function:
            fp_functions.add(func_id)

    total_positives, total_negatives = count_ir_files(ir_dir)
    total_files = total_positives + total_negatives

    tp = len(tp_functions)
    fp = len(fp_functions)
    fn = total_positives - tp
    tn = total_negatives - fp

    print("\n--- Clang Static Analyzer Evaluation Report ---")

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


def main():
    parser = argparse.ArgumentParser(
        description="Parse a Clang Static Analyzer (CSA) HTML report to evaluate performance for specific bug types."
    )
    parser.add_argument(
        "html_file", help="Path to the input CSA index.html report file."
    )
    parser.add_argument(
        "ir_dir",
        help="Path to the directory containing generated IR files, used for calculating the baseline.",
    )
    parser.add_argument(
        "--bug-types",
        nargs="+",
        metavar="TYPE",
        required=True,
        help="One or more exact bug type strings to filter for from the report (e.g., 'Out-of-bound array access').",
    )
    args = parser.parse_args()
    validate_csa_report(args.html_file, args.ir_dir, args.bug_types)


if __name__ == "__main__":
    main()
