"""PDF text with code recognised by its monospace font. A PDF has no other record of it."""

import io
import re
from collections import Counter

import pdfplumber

from drafting.extraction.code import Writer, is_mono_font

MAX_PAGES = 200


def read(data):
    from drafting.extraction import ExtractionError

    with pdfplumber.open(io.BytesIO(data)) as document:
        if len(document.pages) > MAX_PAGES:
            raise ExtractionError(f"PDFs are limited to {MAX_PAGES} pages.")
        pages, cut_pages = [], []
        for number, page in enumerate(document.pages, start=1):
            if _has_cut_code(page):
                cut_pages.append(number)
            pages.append([_line(line, page.height) for line in page.extract_text_lines(return_chars=True)])
            page.close()

    return _write(pages), _warnings(cut_pages)


def _write(pages):
    repeated = _running_heads(pages)
    writer, block = Writer(), []
    for lines in pages:
        for line in lines:
            if line["margin"] and _shape(line["text"]) in repeated:
                continue
            if line["mono"]:
                block.append(line)
            else:
                _add_code(writer, block)
                writer.add_text(line["text"])
    _add_code(writer, block)
    return writer.result()


def _add_code(writer, block):
    """Indentation is measured from the leftmost line of the same block."""
    left = min((line["x0"] for line in block), default=0)
    for line in block:
        indent = round((line["x0"] - left) / line["width"]) if line["width"] else 0
        writer.add_code(" " * indent + line["text"])
    block.clear()


def _line(line, page_height):
    solid = [c for c in line["chars"] if c["text"].strip()]
    mono = bool(solid) and sum(is_mono_font(c["fontname"]) for c in solid) > 0.9 * len(solid)
    widths = sorted(c["width"] for c in solid)
    return {
        "text": line["text"],
        "mono": mono,
        "x0": line["x0"],
        "width": widths[len(widths) // 2] if widths else 0,
        "margin": line["top"] < page_height * 0.07 or line["bottom"] > page_height * 0.93,
    }


def _shape(text):
    return re.sub(r"\d+", "0", text.strip())


def _running_heads(pages):
    """Headers and footers: margin lines that recur on most pages, page numbers aside."""
    if len(pages) < 3:
        return set()
    counts = Counter(shape for lines in pages for shape in {_shape(l["text"]) for l in lines if l["margin"]})
    return {shape for shape, count in counts.items() if count >= max(3, len(pages) // 2)}


def _has_cut_code(page):
    """Code reaching the right margin was probably cut off when the PDF was made.

    Printing a web page clips long lines at the margin, so the margin is taken to be as wide
    on the right as it is on the left.
    """
    solid = [c for c in page.chars
             if c["text"].strip() and page.height * 0.07 < c["top"] < page.height * 0.93]
    if not solid:
        return False
    margin = page.width - max(min(c["x0"] for c in solid), 0)
    return any(c["x1"] + c["width"] / 2 >= margin and is_mono_font(c["fontname"]) for c in solid)


def _warnings(cut_pages):
    if not cut_pages:
        return []
    where = ", ".join(str(n) for n in cut_pages[:10]) + (" and more" if len(cut_pages) > 10 else "")
    return [f"Some lines of code reach the right margin in this PDF and may be cut off (page {where}). "
            "Check any notes about that code."]


def page_count(data):
    with pdfplumber.open(io.BytesIO(data)) as document:
        return len(document.pages)
