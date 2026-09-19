#!/usr/bin/env python3
"""Extract text content from PowerPoint (.pptx) files.

Usage:
    ./read_pptx.py <file.pptx>

Returns slide-by-slide text content, including:
- Slide titles
- Body text
- Notes
- Tables (text only)
"""

import sys
from pathlib import Path
from pptx import Presentation


def read_pptx(file_path):
    """Extract all text from a PowerPoint file."""
    prs = Presentation(file_path)
    output = []

    for i, slide in enumerate(prs.slides, start=1):
        slide_text = []
        slide_text.append(f"=== Slide {i} ===\n")

        # Extract text from all shapes
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                slide_text.append(shape.text.strip())

            # Handle tables
            if shape.has_table:
                table = shape.table
                table_text = []
                for row in table.rows:
                    row_text = [cell.text.strip() for cell in row.cells]
                    table_text.append(" | ".join(row_text))
                if table_text:
                    slide_text.append("\nTable:")
                    slide_text.extend(table_text)

        # Extract notes
        if slide.has_notes_slide:
            notes_frame = slide.notes_slide.notes_text_frame
            if notes_frame and notes_frame.text.strip():
                slide_text.append("\nNotes:")
                slide_text.append(notes_frame.text.strip())

        if len(slide_text) > 1:  # More than just the slide header
            output.append("\n".join(slide_text))

    return "\n\n".join(output)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: read_pptx.py <file.pptx>", file=sys.stderr)
        sys.exit(1)

    file_path = Path(sys.argv[1])
    if not file_path.exists():
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        sys.exit(1)

    try:
        content = read_pptx(file_path)
        print(content)
    except Exception as e:
        print(f"Error reading PowerPoint: {e}", file=sys.stderr)
        sys.exit(1)
