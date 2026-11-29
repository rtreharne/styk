"""Word and PowerPoint. Code is recognised by a code style or a monospace font.

Typed equations become LaTeX. The libraries' own `text` leaves them out altogether.
"""

import io
import re

from docx import Document
from docx.table import Table
from docx.text.run import Run
from pptx import Presentation

from drafting.extraction.code import Writer, is_mono_font
from drafting.extraction.equations import M, Equations

CODE_STYLE = re.compile(r"code|preformatted|source|verbatim", re.I)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
A14_MATHS = "{http://schemas.microsoft.com/office/drawing/2010/main}m"
OLE = "{urn:schemas-microsoft-com:office:office}OLEObject"


def read_docx(data):
    document = Document(io.BytesIO(data))
    writer, equations = Writer(), Equations()
    for item in document.iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                writer.add_text(" | ".join(
                    " ".join(_docx_text(p, equations) for p in cell.paragraphs) for cell in row.cells))
        else:
            _add_paragraph(writer, _docx_text(item, equations), _is_docx_code(item))
    warnings = equations.warnings()
    if any("Equation" in o.get("ProgID", "") for o in document.element.iter(OLE)):
        warnings.append("This file has equations made with an older equation editor, which are pictures "
                        "and cannot be read. Check the notes where they should be.")
    return writer.result(), warnings


def _docx_text(paragraph, equations):
    if next(paragraph._p.iter(M + "oMath"), None) is None:
        return paragraph.text

    def walk(element):
        for child in element:
            if child.tag == W + "r":
                yield Run(child, paragraph).text
            elif child.tag == M + "oMathPara":
                yield equations.block(child)
            elif child.tag == M + "oMath":
                yield equations.inline(child)
            elif child.tag != W + "del":
                yield from walk(child)

    return "".join(walk(paragraph._p))


def _is_docx_code(paragraph):
    style = paragraph.style
    if style is not None and CODE_STYLE.search(style.name or ""):
        return True
    runs = [r for r in paragraph.runs if r.text.strip()]
    inherited = style.font.name if style is not None else None
    return bool(runs) and all(is_mono_font(r.font.name or inherited) for r in runs)


def read_pptx(data):
    writer, equations = Writer(), Equations()
    for number, slide in enumerate(Presentation(io.BytesIO(data)).slides, start=1):
        _unwrap_alternatives(slide._element)
        writer.add_text(f"Slide {number}")
        for shape in _shapes(slide.shapes):
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    runs = [r for r in paragraph.runs if r.text.strip()]
                    code = bool(runs) and all(is_mono_font(r.font.name) for r in runs)
                    for line in _slide_text(paragraph, equations).replace("\v", "\n").split("\n"):
                        _add_paragraph(writer, line, code)
            elif getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    writer.add_text(" | ".join(
                        " ".join(_slide_text(p, equations) for p in cell.text_frame.paragraphs)
                        for cell in row.cells))
        writer.end_code()
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            writer.add_text(slide.notes_slide.notes_text_frame.text)
    return writer.result(), equations.warnings()


def _unwrap_alternatives(slide):
    """PowerPoint puts anything holding an equation inside a choice that python-pptx skips."""
    for alternative in list(slide.iter(MC + "AlternateContent")):
        choice, parent = alternative.find(MC + "Choice"), alternative.getparent()
        if choice is not None:
            for child in list(choice):
                alternative.addprevious(child)
        parent.remove(alternative)


def _slide_text(paragraph, equations):
    if next(paragraph._p.iter(A14_MATHS), None) is None:
        return paragraph.text
    parts = []
    for child in paragraph._p:
        if child.tag in (A + "r", A + "fld"):
            parts.append(child.findtext(A + "t") or "")
        elif child.tag == A + "br":
            parts.append("\v")
        elif child.tag == A14_MATHS:
            for item in child:
                if item.tag == M + "oMathPara":
                    parts.append(equations.block(item))
                elif item.tag == M + "oMath":
                    parts.append(equations.inline(item))
    return "".join(parts)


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
