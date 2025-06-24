#!/usr/bin/env python3
import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter


# Define a default set of memory-related Cppcheck error IDs
DEFAULT_MEMORY_ERROR_IDS = {
    "memleak",  # Memory leak
    "memleakOnRealloc",  # Memory leak on realloc
    "nullPointer",  # Null pointer dereference
    "arrayIndexOutOfBounds",  # Array index out of bounds
    "bufferAccessOutOfBounds",  # Buffer access out of bounds
    "arrayIndexOutOfBoundsCond",
    "doubleFree",  # Double free
    "useAfterFree",  # Use after free
    "uninitvar",  # Use of uninitialized variable
    "uninitdata",  # Uninitialized data
    "invalidfree",  # Invalid free
    "resourceLeak",  # Resource leak
    "leakReturnValNotUsed",  # Leak because return value is not used
}


def extract_error_counts(xml_file):
    """Parses an XML file and counts occurrences of each error ID."""
    try:
        tree = ET.parse(xml_file)
        root = tree.getroot()
    except (ET.ParseError, FileNotFoundError) as e:
        print(f"Error: Could not process file {xml_file}: {e}", file=sys.stderr)
        return Counter()

    counts = Counter()
    for error in root.findall(".//error"):
        error_id = error.get("id")
        if error_id:
            counts[error_id] += 1
    return counts


# 缓存已解析文件的函数映射，以避免重复读取和解析
FUNCTION_MAP_CACHE = {}


def _parse_c_file(file_path):
    if file_path in FUNCTION_MAP_CACHE:
        return FUNCTION_MAP_CACHE[file_path]

    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        # 在 find_all_c_functions 中处理，这里返回空列表
        return []

    functions = []
    in_comment_block = False
    for i, line in enumerate(lines):
        stripped_line = line.strip()
        if not stripped_line:
            continue
        if stripped_line.startswith("/*"):
            in_comment_block = True
        if in_comment_block:
            if "*/" in stripped_line:
                in_comment_block = False
            continue
        if stripped_line.startswith("//") or stripped_line.startswith("#"):
            continue
        if re.match(r"^(if|for|while|switch|else|do|return)\b", stripped_line):
            continue
        if (
            "(" in stripped_line
            and ")" in stripped_line
            and not stripped_line.rstrip().endswith(";")
        ):
            func_match = re.search(r"(\w+)\s*\(", stripped_line)
            if not func_match:
                continue
            func_name = func_match.group(1)
            if func_name in ["if", "for", "while", "switch", "else", "do", "return"]:
                continue

            has_opening_brace = False
            if "{" in stripped_line:
                has_opening_brace = True
            else:
                for j in range(i + 1, min(i + 4, len(lines))):
                    next_line = lines[j].strip()
                    if (
                        not next_line
                        or next_line.startswith("//")
                        or next_line.startswith("#")
                    ):
                        continue
                    if "{" in next_line:
                        has_opening_brace = True
                        break
                    if ";" in next_line:
                        break
            if has_opening_brace:
                functions.append({"name": func_name, "start_line": i + 1})

    FUNCTION_MAP_CACHE[file_path] = functions
    return functions


def get_function_for_line(file_path, line_number):
    """Finds the name of the function containing the given line number."""
    functions_in_file = _parse_c_file(file_path)
    if not functions_in_file:
        return "(global scope)"
    # Iterate backwards to find the last function defined before the line number
    for func in reversed(functions_in_file):
        if line_number >= func["start_line"]:
            return func["name"]
    return "(global scope)"


def count_ir_files(ir_dir):
    """Counts the total number of files in a directory and divides it for good/bad baselines."""
    print(f"\nCounting baseline files from {ir_dir}...", file=sys.stderr)
    try:
        file_count = sum(len(files) for _, _, files in os.walk(ir_dir))
        if file_count == 0:
            print(
                f"Warning: No files found in directory {ir_dir}. Baselines will be 0.",
                file=sys.stderr,
            )
            return 0, 0
        total_bad = file_count // 2
        total_good = file_count // 2
        print(f"Counting complete: Found {file_count} total files.", file=sys.stderr)
        return total_good, total_bad
    except FileNotFoundError:
        print(f"Error: Baseline directory not found: {ir_dir}", file=sys.stderr)
        return 0, 0


def validate_cppcheck_reports(
    xml_files, testcases_base_dir, ir_dir, error_ids_to_check
):
    """
    Parses Cppcheck XMLs, validates findings directly, and calculates metrics.
    """
    tp_functions = set()
    fp_functions = set()

    print(f"\nAnalyzing {len(xml_files)} Cppcheck report(s)...", file=sys.stderr)
    for xml_file in xml_files:
        try:
            tree = ET.parse(xml_file)
            root = tree.getroot()
        except (ET.ParseError, FileNotFoundError) as e:
            print(f"Error: Could not process file {xml_file}: {e}", file=sys.stderr)
            continue

        for error in root.findall(".//error"):
            error_id = error.get("id")
            if error_id not in error_ids_to_check:
                continue

            location = error.find("location")
            if location is None:
                continue

            relative_path = location.get("file")
            line_str = location.get("line")

            # if not relative_path or not line_str or not relative_path.endswith(".c"):
            #     continue

            full_path = os.path.join(testcases_base_dir, relative_path)
            function_name = get_function_for_line(full_path, int(line_str))

            if function_name == "(global scope)":
                continue

            func_id = (full_path, function_name)
            is_bad_function = "bad" in function_name
            is_good_function = "good" in function_name and not is_bad_function

            if is_bad_function:
                tp_functions.add(func_id)
            elif is_good_function:
                fp_functions.add(func_id)

    # --- Metrics Calculation ---
    total_positives, total_negatives = count_ir_files(ir_dir)
    total_files = total_positives + total_negatives

    tp = len(tp_functions)
    fp = len(fp_functions)
    fn = total_positives - tp
    tn = total_negatives - fp

    print("\n--- Cppcheck Evaluation Report ---")
    print(f"Error IDs Analyzed: {', '.join(sorted(list(error_ids_to_check)))}")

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
        description="Parses Cppcheck XML reports, validates findings against a baseline, and calculates performance metrics."
    )
    parser.add_argument(
        "xml_files",
        metavar="FILE",
        nargs="*",
        help="Path to one or more Cppcheck XML report files.",
    )
    parser.add_argument(
        "testsuite_dir",
        help="Root directory path of the Juliet test cases (e.g., '.../testcases/').",
    )
    parser.add_argument(
        "ir_dir",
        help="Path to the directory containing generated IR files for baseline calculation.",
    )
    parser.add_argument(
        "-e",
        "--errors",
        nargs="+",
        metavar="ID",
        help="One or more error IDs to report. If not provided, defaults to a set of memory-related errors.",
    )
    parser.add_argument(
        "--list-errors",
        action="store_true",
        help="List all available error IDs found in the reports and their counts, then exit.",
    )

    args = parser.parse_args()

    if not args.xml_files:
        parser.error("At least one XML file must be provided.")

    if args.list_errors:
        total_counts = Counter()
        for xml_file in args.xml_files:
            total_counts.update(extract_error_counts(xml_file))

        if not total_counts:
            print("No reportable error IDs found in the provided files.")
        else:
            print("List of available error IDs and their counts found in the reports:")
            max_len = (
                max(len(eid) for eid in total_counts.keys()) if total_counts else 0
            )
            for error_id, count in sorted(total_counts.items()):
                print(f"  - {error_id:<{max_len}} : {count} time(s)")
        sys.exit(0)

    if args.errors:
        error_ids_to_check = set(args.errors)
        print(
            f"Will report specified errors: {', '.join(error_ids_to_check)}",
            file=sys.stderr,
        )
    else:
        error_ids_to_check = DEFAULT_MEMORY_ERROR_IDS
        print(f"Will report default memory-related errors.", file=sys.stderr)

    validate_cppcheck_reports(
        args.xml_files, args.testsuite_dir, args.ir_dir, error_ids_to_check
    )


if __name__ == "__main__":
    main()
