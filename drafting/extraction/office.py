"""Word and PowerPoint. Code is recognised by a code style or a monospace font."""

import io
import re

from docx import Document
from docx.table import Table
from pptx import Presentation

from drafting.extraction.code import Writer, is_mono_font

CODE_STYLE = re.compile(r"code|preformatted|source|verbatim", re.I)


def read_docx(data):
    document = Document(io.BytesIO(data))
    writer = Writer()
    for item in document.iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                writer.add_text(" | ".join(cell.text for cell in row.cells))
        else:
            _add_paragraph(writer, item.text, _is_docx_code(item))
    return writer.result(), []


def _is_docx_code(paragraph):
    style = paragraph.style
    if style is not None and CODE_STYLE.search(style.name or ""):
        return True
    runs = [r for r in paragraph.runs if r.text.strip()]
    inherited = style.font.name if style is not None else None
    return bool(runs) and all(is_mono_font(r.font.name or inherited) for r in runs)


def read_pptx(data):
    writer = Writer()
    for number, slide in enumerate(Presentation(io.BytesIO(data)).slides, start=1):
        writer.add_text(f"Slide {number}")
        for shape in _shapes(slide.shapes):
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    runs = [r for r in paragraph.runs if r.text.strip()]
                    code = bool(runs) and all(is_mono_font(r.font.name) for r in runs)
                    for line in paragraph.text.replace("\v", "\n").split("\n"):
                        _add_paragraph(writer, line, code)
            elif getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    writer.add_text(" | ".join(cell.text for cell in row.cells))
        writer.end_code()
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            writer.add_text(slide.notes_slide.notes_text_frame.text)
    return writer.result(), []


def _shapes(shapes):
    for shape in shapes:
        if hasattr(shape, "shapes"):  # a group
            yield from _shapes(shape.shapes)
        else:
            yield shape


def _add_paragraph(writer, text, code):
    # A blank line inside code belongs to the code.
    if code or (writer.code and not text.strip()):
        for line in text.split("\n"):
            writer.add_code(line)
    else:
        writer.add_text(text)
