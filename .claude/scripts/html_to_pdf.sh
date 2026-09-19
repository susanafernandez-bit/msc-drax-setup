#!/bin/bash
# Convert an HTML file to a PDF whose links work in Google Drive's preview.
#
# Usage:  html_to_pdf.sh input.html [output.pdf]
#
# Two steps, and BOTH are required:
#   1. Headless Chrome renders the HTML, keeping links as real PDF annotations
#      (the macOS Print > Save as PDF dialog throws all links away).
#   2. PDFKit re-saves the file. Chrome writes internal section links as a
#      named-destination tree, which Google Drive's preview viewer silently
#      ignores, so the contents list looks dead. The re-save rewrites them as
#      /GoTo actions, which Drive does follow.
#
# The re-save inflates the file (Chrome's per-glyph images get re-encoded), so
# expect roughly 10x growth. That size IS the working links. Do not "optimise"
# it away by skipping step 2 -- that regression was hit on 31 July 2026.
#
# Verify afterwards with:  check_pdf_links.swift <output.pdf>

set -euo pipefail

SRC="${1:?usage: html_to_pdf.sh input.html [output.pdf]}"
[ -f "$SRC" ] || { echo "no such file: $SRC" >&2; exit 1; }
ABS_SRC="$(cd "$(dirname "$SRC")" && pwd)/$(basename "$SRC")"
DST="${2:-${ABS_SRC%.*}.pdf}"

CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
[ -x "$CHROME" ] || { echo "Google Chrome not found at $CHROME" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Step 1 - render
"$CHROME" --headless --disable-gpu --no-pdf-header-footer \
  --print-to-pdf="$TMP/raw.pdf" "file://$ABS_SRC" 2>&1 \
  | grep -viE "fontconfig|DevTools|bytes written" || true
[ -s "$TMP/raw.pdf" ] || { echo "Chrome produced no PDF" >&2; exit 1; }

# Step 2 - PDFKit re-save, so internal links work in Drive
cat > "$TMP/resave.swift" <<'SWIFT'
import PDFKit
import Foundation
let src = CommandLine.arguments[1], dst = CommandLine.arguments[2]
guard let doc = PDFDocument(url: URL(fileURLWithPath: src)) else {
    FileHandle.standardError.write("cannot open PDF\n".data(using: .utf8)!); exit(1)
}
guard doc.write(to: URL(fileURLWithPath: dst)) else {
    FileHandle.standardError.write("PDF write failed\n".data(using: .utf8)!); exit(1)
}
SWIFT
swiftc -O "$TMP/resave.swift" -o "$TMP/resave" 2>&1 | grep -v warning || true
"$TMP/resave" "$TMP/raw.pdf" "$TMP/final.pdf"

# Sanity check: /GoTo must be present, or Drive will ignore the section links.
if ! grep -qa "/GoTo" "$TMP/final.pdf"; then
  echo "WARNING: no /GoTo actions found - section links will not work in Drive" >&2
fi

cp "$TMP/final.pdf" "$DST"
printf 'wrote %s (%s bytes)\n' "$DST" "$(stat -f%z "$DST")"
