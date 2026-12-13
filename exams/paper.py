"""The question paper as a PDF. Text from a model or an upload is escaped before any markup."""

import re
import textwrap
import base64
from io import BytesIO
from itertools import groupby
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import black
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (HRFlowable, Image, KeepTogether, Paragraph, Preformatted, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from courses.templatetags.richtext import _FENCE, _spans
from exams import typeset
from practice.figures.pdf import drawing

# DejaVu has the Greek letters, arrows and symbols that science and maths papers need.
FONTS = Path("/usr/share/fonts/truetype/dejavu")
CODE_COLUMNS = 78

for _name, _file in (("Body", "DejaVuSerif"), ("Body-Bold", "DejaVuSerif-Bold"), ("Mono", "DejaVuSansMono")):
    pdfmetrics.registerFont(TTFont(_name, FONTS / f"{_file}.ttf"))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")
# The paper is set in Baskerville (see fonts/README.md); DejaVu fills in what it has no letter for.
for _name, _file in (("Serif", "STYKSerif-Regular"), ("Serif-Bold", "STYKSerif-Bold")):
    pdfmetrics.registerFont(TTFont(_name, Path(__file__).parent / "fonts" / f"{_file}.ttf"))
pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-Bold", italic="Serif", boldItalic="Serif-Bold")
_HAS = set(pdfmetrics.getFont("Serif").face.charToGlyph)

TEXT = ParagraphStyle("text", fontName="Serif", fontSize=11, leading=16, spaceAfter=4)
TITLE = ParagraphStyle("title", parent=TEXT, fontName="Serif-Bold", fontSize=16, leading=22, spaceAfter=8)
NUMBER = ParagraphStyle("number", parent=TEXT, fontName="Serif-Bold", spaceAfter=2)
HOW = ParagraphStyle("how", parent=TEXT, fontSize=9, leading=12)
OPTION = ParagraphStyle("option", parent=TEXT, leftIndent=18, firstLineIndent=-18, spaceAfter=2)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=9, leading=12, leftIndent=10, spaceBefore=2, spaceAfter=6)


def _filled(text, fallback="Body"):
    """Escaped, with any character Baskerville lacks (Greek, arrows) set in DejaVu."""
    parts = []
    for lacking, run in groupby(text, key=lambda c: ord(c) not in _HAS and not c.isspace()):
        run = escape("".join(run))
        parts.append(f'<font name="{fallback}">{run}</font>' if lacking else run)
    return "".join(parts)


def _inline_picture(source, display=False):
    """An inline picture of maths, sitting on the text's baseline."""
    picture = typeset.picture(source, display)
    data = base64.b64encode(picture.png).decode()
    return (f'<img src="data:image/png;base64,{data}" width="{picture.width:.2f}" height="{picture.height:.2f}" '
            f'valign="{-picture.below:.2f}"/>')


def _marked_up(text):
    """Escaped text with inline code in the monospace font and maths set as pictures.

    Raises MathsError if the maths cannot be set: an exam is never printed with maths missing.
    """
    parts = []
    for kind, content, source in _spans(text):
        if kind == "code":
            parts.append(f'<font name="Mono">{escape(content)}</font>')
        elif kind == "dollar":
            parts.append("$")
        elif kind in ("display", "inline"):
            parts.append(_inline_picture(content, kind == "display"))
        else:
            parts.append(_filled(content))
    return "".join(parts)


def _wrapped_code(code):
    """Long lines continue on the next, indented, instead of running off the page."""
    lines = []
    for line in code.expandtabs(4).split("\n"):
        if len(line) <= CODE_COLUMNS:
            lines.append(line)
            continue
        indent = " " * min(len(line) - len(line.lstrip()) + 4, CODE_COLUMNS // 2)
        lines.extend(textwrap.wrap(line, CODE_COLUMNS, subsequent_indent=indent, drop_whitespace=False,
                                   replace_whitespace=False))
    return "\n".join(lines)


def _paragraphs(part):
    """A paragraph of prose, with any display equation on a line of its own."""
    run, found = [], []
    for kind, content, source in _spans(part):
        if kind == "display":
            if "".join(run).strip():
                found.append(Paragraph("".join(run).strip(), TEXT))
            run = []
            picture = typeset.picture(content, True)
            found.append(Image(BytesIO(picture.png), width=picture.width, height=picture.height, hAlign="CENTER"))
        elif kind == "code":
            run.append(f'<font name="Mono">{escape(content)}</font>')
        elif kind == "dollar":
            run.append("$")
        elif kind == "inline":
            run.append(_inline_picture(content))
        else:
            run.append(_filled(content))
    if "".join(run).strip():
        found.append(Paragraph("".join(run).strip(), TEXT))
    return found


def _stem(stem):
    pieces = _FENCE.split(stem.replace("\r\n", "\n"))
    for index in range(0, len(pieces), 3):
        for part in re.split(r"\n\s*\n", pieces[index]):
            if part.strip():
                yield from _paragraphs(part.strip())
        if index + 2 < len(pieces):
            yield Preformatted(_wrapped_code(pieces[index + 2].rstrip("\n")), CODE)


FIGURE_WIDTH, OPTION_FIGURE_WIDTH = 95 * mm, 62 * mm


def _figure(data, width):
    return drawing(data, width, font="Body", bold="Body-Bold")


def _options(question):
    if not any(o.get("figure") for o in question.options):
        return [Paragraph(f"<b>{chr(65 + i)}</b>&nbsp;&nbsp;{_marked_up(o['text'])}", OPTION)
                for i, o in enumerate(question.options)]
    # Graphs as the options: two to a row, each under its letter.
    cells = []
    for i, option in enumerate(question.options):
        cell = [Paragraph(f"<b>{chr(65 + i)}</b>", OPTION)]
        if option.get("figure"):
            cell.append(_figure(option["figure"], OPTION_FIGURE_WIDTH))
        if option["text"]:
            cell.append(Paragraph(_marked_up(option["text"]), OPTION))
        cells.append(cell)
    rows = [cells[i:i + 2] + [""] * (2 - len(cells[i:i + 2])) for i in range(0, len(cells), 2)]
    table = Table(rows, colWidths=[75 * mm, 75 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4 * mm)]))
    return [table]


def _question(number, question):
    how = "Choose one." if question.kind == "mcq" else "Choose all that apply."
    # A heavy rule above each question. It is kept with its question, so never stranded at a page end.
    rule = HRFlowable(width="100%", thickness=1.8, color=black, spaceBefore=5 * mm, spaceAfter=3 * mm)
    source = [Paragraph(_filled(question.source), HOW)] if getattr(question, "source", "") else []
    figure = [_figure(question.figure, FIGURE_WIDTH)] if getattr(question, "figure", None) else []
    return KeepTogether([rule, Paragraph(f"Question {number}", NUMBER), *source, *_stem(question.stem),
                         *figure, Spacer(1, 2 * mm), Paragraph(how, HOW), *_options(question)])


def make_paper(course_title, exam_title, checked_by, questions):
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, title=f"{course_title}: {exam_title}", author=checked_by,
                                 leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm)

    def footer(canvas, doc):
        # Plain drawing has no fallback letters, so a title that needs them keeps to DejaVu.
        title_font = "Serif" if all(ord(c) in _HAS for c in exam_title) else "Body"
        title = exam_title
        while title and stringWidth(title, title_font, 8) > 70 * mm:
            title = title[:-1]
        canvas.setFont(title_font, 8)
        canvas.drawString(20 * mm, 10 * mm, title)
        canvas.setFont("Serif", 8)
        canvas.drawCentredString(A4[0] / 2, 10 * mm, "S T Y K")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {doc.page}")

    story = [
        Paragraph(_filled(course_title), TEXT),
        Paragraph(_filled(exam_title, "Body-Bold"), TITLE),
        Paragraph(f"Answer all {len(questions)} questions on the separate answer sheet. Marks written on "
                  "this paper are not read. For “choose all that apply”, fill every correct bubble: the "
                  "mark is given only for exactly the right set.", TEXT),
        Spacer(1, 3 * mm),
        *(_question(number, q) for number, q in enumerate(questions, start=1)),
    ]
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
