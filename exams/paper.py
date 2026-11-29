"""The question paper as a PDF. Text from a model or an upload is escaped before any markup."""

import re
import textwrap
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, Preformatted, SimpleDocTemplate, Spacer

from courses.templatetags.richtext import _FENCE, _INLINE

# DejaVu has the Greek letters, arrows and symbols that science and maths papers need.
FONTS = Path("/usr/share/fonts/truetype/dejavu")
CODE_COLUMNS = 78

for _name, _file in (("Body", "DejaVuSerif"), ("Body-Bold", "DejaVuSerif-Bold"), ("Mono", "DejaVuSansMono")):
    pdfmetrics.registerFont(TTFont(_name, FONTS / f"{_file}.ttf"))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")

TEXT = ParagraphStyle("text", fontName="Body", fontSize=11, leading=16, spaceAfter=4)
TITLE = ParagraphStyle("title", parent=TEXT, fontName="Body-Bold", fontSize=16, leading=22, spaceAfter=8)
NUMBER = ParagraphStyle("number", parent=TEXT, fontName="Body-Bold", spaceAfter=2)
HOW = ParagraphStyle("how", parent=TEXT, fontSize=9, leading=12)
OPTION = ParagraphStyle("option", parent=TEXT, leftIndent=18, firstLineIndent=-18, spaceAfter=2)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=9, leading=12, leftIndent=10, spaceBefore=2, spaceAfter=6)


def _marked_up(text):
    """Escaped text with inline code set in the monospace font."""
    return _INLINE.sub(r'<font name="Mono">\1</font>', escape(text))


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


def _stem(stem):
    pieces = _FENCE.split(stem.replace("\r\n", "\n"))
    for index in range(0, len(pieces), 3):
        for part in re.split(r"\n\s*\n", pieces[index]):
            if part.strip():
                yield Paragraph(_marked_up(part.strip()), TEXT)
        if index + 2 < len(pieces):
            yield Preformatted(_wrapped_code(pieces[index + 2].rstrip("\n")), CODE)


def _question(number, question):
    how = "Choose one." if question.kind == "mcq" else "Choose all that apply."
    options = [
        Paragraph(f"<b>{chr(65 + i)}</b>&nbsp;&nbsp;{_marked_up(o['text'])}", OPTION)
        for i, o in enumerate(question.options)
    ]
    return KeepTogether([Paragraph(f"Question {number}", NUMBER), *_stem(question.stem),
                         Paragraph(how, HOW), *options, Spacer(1, 6 * mm)])


def make_paper(course_title, exam_title, checked_by, questions):
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, title=f"{course_title}: {exam_title}", author=checked_by,
                                 leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm)

    def footer(canvas, doc):
        canvas.setFont("Body", 8)
        canvas.drawString(20 * mm, 10 * mm, f"{exam_title}"[:80])
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {doc.page}")

    story = [
        Paragraph(escape(course_title), TEXT),
        Paragraph(escape(exam_title), TITLE),
        Paragraph(f"Answer all {len(questions)} questions on the separate answer sheet. Marks written on "
                  "this paper are not read. For “choose all that apply”, fill every correct bubble: the "
                  "mark is given only for exactly the right set.", TEXT),
        Paragraph(f"Questions were drafted with AI and checked by {escape(checked_by)}.", HOW),
        Spacer(1, 8 * mm),
        *(_question(number, q) for number, q in enumerate(questions, start=1)),
    ]
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
