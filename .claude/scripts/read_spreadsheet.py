#!/usr/bin/env python3
"""Read an .xlsx / .xlsm / .csv file and print it as Markdown tables.

Why this exists: the built-in Read tool cannot open spreadsheets, the same way it
cannot open PDFs on this Mac. This converts a spreadsheet to plain text so it can
be read in a conversation.

Usage:
    python3 read_spreadsheet.py "/path/to/file.xlsx"
    python3 read_spreadsheet.py "/path/to/file.xlsx" --sheet "Sheet2"
    python3 read_spreadsheet.py "/path/to/file.xlsx" --max-rows 200
    python3 read_spreadsheet.py "/path/to/file.xlsx" --list

Google Sheets (.gsheet) files are pointers, not data. Open the sheet in the
browser and use File > Download > Microsoft Excel (.xlsx), then run this on the
downloaded file.
"""

import argparse
import csv
import os
import sys


def clean(value):
    if value is None:
        return ""
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("|", "\\|")
    return " ".join(text.split()).strip()


def print_rows(rows, title, max_rows):
    rows = [r for r in rows if any(clean(c) for c in r)]
    if not rows:
        print(f"\n## {title}\n\n_(empty)_")
        return
    width = max(len(r) for r in rows)
    truncated = len(rows) > max_rows
    rows = rows[:max_rows]
    print(f"\n## {title}\n")
    header = [clean(c) or f"col{i + 1}" for i, c in enumerate(list(rows[0]) + [""] * (width - len(rows[0])))]
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * width)
    for row in rows[1:]:
        cells = [clean(c) for c in list(row) + [""] * (width - len(row))]
        print("| " + " | ".join(cells) + " |")
    if truncated:
        print(f"\n_(truncated at {max_rows} rows. Re-run with --max-rows for more.)_")


def read_xlsx(path, sheet, max_rows, list_only):
    try:
        import openpyxl
    except ImportError:
        sys.exit("openpyxl is not installed. Run: python3 -m pip install --user openpyxl")

    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    names = book.sheetnames
    print(f"# {os.path.basename(path)}\n")
    print(f"**Sheets** ({len(names)}): " + ", ".join(names))
    if list_only:
        return
    targets = [sheet] if sheet else names
    for name in targets:
        if name not in names:
            sys.exit(f"No sheet named {name!r}. Available: {', '.join(names)}")
        print_rows(list(book[name].iter_rows(values_only=True)), name, max_rows)


def read_csv(path, max_rows):
    print(f"# {os.path.basename(path)}\n")
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
        print_rows(list(csv.reader(handle)), "CSV", max_rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--sheet", help="Read one named sheet only")
    parser.add_argument("--max-rows", type=int, default=300)
    parser.add_argument("--list", action="store_true", help="List sheet names only")
    args = parser.parse_args()

    path = os.path.expanduser(args.path)
    if not os.path.exists(path):
        sys.exit(f"Not found: {path}")

    extension = os.path.splitext(path)[1].lower()
    if extension in (".xlsx", ".xlsm"):
        read_xlsx(path, args.sheet, args.max_rows, args.list)
    elif extension in (".csv", ".tsv", ".txt"):
        read_csv(path, args.max_rows)
    elif extension == ".gsheet":
        sys.exit(
            "That is a Google Sheets pointer, not the data. Open it in the browser, "
            "then File > Download > Microsoft Excel (.xlsx) and run this on the download."
        )
    elif extension == ".numbers":
        sys.exit("Numbers files are not readable. Export to .xlsx or .csv from Numbers first.")
    else:
        sys.exit(f"Unsupported file type: {extension}")


if __name__ == "__main__":
    main()
