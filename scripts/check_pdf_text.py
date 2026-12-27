"""Report how many pages of each PDF have selectable text.

Prints counts only, never page contents, so it is safe to run on the locked report.
Usage: uv run scripts/check_pdf_text.py report.pdf [more.pdf ...]
"""
# /// script
# requires-python = ">=3.12"
# dependencies = ["pymupdf"]
# ///
import sys

import pymupdf

MIN_CHARS = 50  # fewer characters than this counts as "no usable text"

for path in sys.argv[1:]:
    with pymupdf.open(path) as doc:
        counts = [len(page.get_text().strip()) for page in doc]
        garbled = sum(page.get_text().count("\ufffd") for page in doc)
    low = [i + 1 for i, n in enumerate(counts) if n < MIN_CHARS]
    print(f"{path}: {len(counts)} pages, {len(counts) - len(low)} with text, "
          f"{sum(counts):,} characters, {garbled} unreadable characters")
    print(f"  pages with little or no text: {low or 'none'}")
