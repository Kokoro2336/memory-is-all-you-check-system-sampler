#!/usr/bin/env python3
import xml.etree.ElementTree as ET
import argparse
import sys
import csv
from collections import Counter

# Define a default set of memory-related Cppcheck error IDs
DEFAULT_MEMORY_ERROR_IDS = {
    'memleak',                  # Memory leak
    'memleakOnRealloc',         # Memory leak on realloc
    'nullPointer',              # Null pointer dereference
    'arrayIndexOutOfBounds',    # Array index out of bounds
    'bufferAccessOutOfBounds',  # Buffer access out of bounds
    'doubleFree',               # Double free
    'useAfterFree',             # Use after free
    'uninitvar',                # Use of uninitialized variable
    'uninitdata',               # Uninitialized data
    'invalidfree',              # Invalid free
    'resourceLeak',             # Resource leak
    'leakReturnValNotUsed'      # Leak because return value is not used
}

def extract_error_counts(xml_file):
    try:
        tree = ET.parse(xml_file)
        root = tree.getroot()
    except (ET.ParseError, FileNotFoundError) as e:
        print(f"Error: Could not process file {xml_file}: {e}", file=sys.stderr)
        return Counter()

    counts = Counter()
    for error in root.findall('.//error'):
        error_id = error.get('id')
        if error_id:
            counts[error_id] += 1
    return counts

def parse_cppcheck_report(xml_file, csv_writer, error_ids_to_check):
    try:
        tree = ET.parse(xml_file)
        root = tree.getroot()
    except (ET.ParseError, FileNotFoundError) as e:
        print(f"Error: Could not process file {xml_file}: {e}", file=sys.stderr)
        return

    for error in root.findall('.//error'):
        error_id = error.get('id')
        
        if error_id in error_ids_to_check:
            severity = error.get('severity')
            msg = error.get('msg')
            
            location = error.find('location')
            if location is not None:
                file_path = location.get('file', 'N/A')
                if file_path.endswith('.c'):
                    line = location.get('line', 'N/A')
                    csv_writer.writerow([file_path, line, error_id, severity, msg])

def main():
    parser = argparse.ArgumentParser(
        description="Parses Cppcheck XML reports and extracts errors to a CSV file based on specified error types."
    )
    parser.add_argument(
        "xml_files",
        metavar="FILE",
        nargs='*',
        help="Path to one or more Cppcheck XML report files."
    )
    parser.add_argument(
        "-o", "--output",
        help="Output CSV file path. If not specified, output to stdout."
    )
    parser.add_argument(
        "-e", "--errors",
        nargs='+',
        metavar='ID',
        help="One or more error IDs to report. If not provided, defaults to memory-related errors."
    )
    parser.add_argument(
        "--list-errors",
        action="store_true",
        help="List all available error IDs found in the reports and their counts, then exit."
    )
    
    args = parser.parse_args()

    if args.list_errors:
        if not args.xml_files:
            parser.error("At least one XML file must be provided when using --list-errors.")
        
        total_counts = Counter()
        for xml_file in args.xml_files:
            total_counts.update(extract_error_counts(xml_file))
        
        if not total_counts:
            print("No reportable error IDs found in the provided files.")
        else:
            print("List of available error IDs and their counts found in the reports:")
            max_len = max(len(eid) for eid in total_counts.keys()) if total_counts else 0
            for error_id, count in sorted(total_counts.items()):
                print(f"  - {error_id:<{max_len}} : {count} time(s)")
        sys.exit(0)

    if not args.xml_files:
        parser.error("XML file(s) must be provided to generate a report.")

    if args.errors:
        error_ids_to_check = set(args.errors)
        print(f"Will report specified errors: {', '.join(error_ids_to_check)}", file=sys.stderr)
    else:
        error_ids_to_check = DEFAULT_MEMORY_ERROR_IDS
        print(f"Will report default memory-related errors.", file=sys.stderr)

    output_file = open(args.output, 'w', newline='', encoding='utf-8') if args.output else sys.stdout
    
    try:
        csv_writer = csv.writer(output_file)
        csv_writer.writerow(['file', 'line', 'error_id', 'severity', 'message'])
        
        for xml_file in args.xml_files:
            print(f"Parsing: {xml_file}...", file=sys.stderr)
            parse_cppcheck_report(xml_file, csv_writer, error_ids_to_check)
    finally:
        if args.output:
            output_file.close()
            print(f"Report generated: {args.output}", file=sys.stderr)

if __name__ == "__main__":
    main()