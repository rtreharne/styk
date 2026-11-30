"""A practice record as one A4 page. Everything is drawn as plain text, never as markup."""

from io import BytesIO

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

import exams.paper  # noqa: F401  (registers the DejaVu fonts)
from practice import records

INK, MUTED, LINE = HexColor("#1a1a1a"), HexColor("#6b6b6b"), HexColor("#dddddd")
GREEN = HexColor("#2f6b3a")
SHADES = [HexColor(c) for c in ("#eeeeee", "#c4ddc8", "#8fbd97", "#559462", "#2f6b3a")]
WIDTH, HEIGHT = A4
LEFT, RIGHT = 20 * mm, WIDTH - 20 * mm
MOST_ROWS = 20


def _fitted(text, font, size, width):
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _text(canvas, x, y, text, size=10, font="Body", colour=INK, width=RIGHT - LEFT, right=False):
    canvas.setFont(font, size)
    canvas.setFillColor(colour)
    (canvas.drawRightString if right else canvas.drawString)(x, y, _fitted(text, font, size, width))


def _rule(canvas, y):
    canvas.setStrokeColor(LINE)
    canvas.line(LEFT, y, RIGHT, y)


def _verification(canvas, url):
    """At the top, as a link, as text to type and as a code to scan."""
    side = 28 * mm
    code = QrCodeWidget(url)
    x0, y0, x1, y1 = code.getBounds()
    drawing = Drawing(side, side, transform=[side / (x1 - x0), 0, 0, side / (y1 - y0), 0, 0])
    drawing.add(code)
    top = HEIGHT - 14 * mm
    renderPDF.draw(drawing, canvas, RIGHT - side, top - side)
    _text(canvas, LEFT, top - 8 * mm, "S T Y K", 13)
    _text(canvas, LEFT, top - 16 * mm, "Verify this record online:", 9, colour=MUTED)
    _text(canvas, LEFT, top - 21 * mm, url, 10, width=RIGHT - LEFT - side - 4 * mm)
    canvas.linkURL(url, (LEFT, top - 22 * mm, LEFT + stringWidth(url, "Body", 10), top - 18 * mm))
    _rule(canvas, top - side - 2 * mm)
    return top - side - 2 * mm


def _calendar(canvas, y, data, about):
    _text(canvas, LEFT, y, "Engagement", 13)
    days = f"{about['active_days']} day{'' if about['active_days'] == 1 else 's'}"
    questions = f"{data['answered']} question{'' if data['answered'] == 1 else 's'}"
    line = f"{questions} answered on {days}"
    if about["first"]:
        line += f", from {about['first']:%-d %B %Y} to {about['latest']:%-d %B %Y}"
    _text(canvas, LEFT, y - 6 * mm, line, 9, colour=MUTED)
    if data.get("sprints"):
        _text(canvas, LEFT, y - 10.5 * mm, f"Sprints: {data['sprints']}, best run {data['sprint_best']} points", 9,
              colour=MUTED)
        y -= 4.5 * mm
    cell, gap = 4.6 * mm, 0.9 * mm
    top = y - 14 * mm
    left = LEFT + 10 * mm
    for row, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        _text(canvas, LEFT, top - row * (cell + gap) - cell + 1.2 * mm, label, 7, colour=MUTED)
    month = None
    for column, week in enumerate(records.calendar(data)):
        x = left + column * (cell + gap)
        if week[0] and week[0]["date"].month != month:
            # Skip a month that only just shows at the left edge, which would collide with the next.
            if month is not None or week[0]["date"].day <= 14:
                _text(canvas, x, top + 1.5 * mm, f"{week[0]['date']:%b}", 7, colour=MUTED)
            month = week[0]["date"].month
        for row, day in enumerate(week):
            if day:
                canvas.setFillColor(SHADES[day["shade"]])
                canvas.rect(x, top - row * (cell + gap) - cell, cell, cell, stroke=0, fill=1)
    below = top - 7 * (cell + gap) - 4 * mm
    _text(canvas, left, below, f"Last {records.WEEKS} weeks. Answers in a day:", 7, colour=MUTED)
    x = left + 55 * mm
    for shade, label in zip(SHADES, ("0", "1–4", "5–9", "10–19", "20+")):
        canvas.setFillColor(shade)
        canvas.rect(x, below - 0.3 * mm, 3 * mm, 3 * mm, stroke=0, fill=1)
        _text(canvas, x + 4 * mm, below, label, 7, colour=MUTED)
        x += 16 * mm
    return below - 6 * mm


def _blocks(canvas, y, blocks):
    columns = (RIGHT - 63 * mm, RIGHT - 48 * mm, RIGHT - 31 * mm, RIGHT - 16 * mm, RIGHT)
    _text(canvas, LEFT, y, "Blocks", 13)
    for x, heading in zip(columns, ("Score", "Mastery", "Coverage", "Answered", "Sprint best")):
        _text(canvas, x, y, heading, 7, colour=MUTED, right=True)
    y -= 3 * mm
    _rule(canvas, y)
    shown = blocks if len(blocks) <= MOST_ROWS else blocks[:MOST_ROWS - 1]
    for block in shown:
        y -= 5 * mm
        _text(canvas, LEFT, y, block["title"], 9, width=62 * mm)
        canvas.setFillColor(LINE)
        canvas.rect(LEFT + 65 * mm, y, 28 * mm, 2.4 * mm, stroke=0, fill=1)
        canvas.setFillColor(GREEN)
        canvas.rect(LEFT + 65 * mm, y, 28 * mm * block["overall"] / 100, 2.4 * mm, stroke=0, fill=1)
        # Records made before sprints were recorded have none to show.
        sprint = block.get("sprint")
        figures = (f"{block['overall']}%", f"{block['mastery']}%", f"{block['coverage']}%", str(block["answered"]),
                   str(sprint["points"]) if sprint else "–")
        for x, figure in zip(columns, figures):
            _text(canvas, x, y, figure, 9, right=True)
    if len(blocks) > len(shown):
        y -= 5 * mm
        _text(canvas, LEFT, y, f"…and {len(blocks) - len(shown)} more blocks: see the record online.", 9,
              colour=MUTED)


def make_record(data, url):
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4)
    canvas.setTitle(f"Practice record: {data['course']}")
    canvas.setAuthor("STYK")
    about = records.summary(data)

    y = _verification(canvas, url) - 10 * mm
    _text(canvas, LEFT, y, "Practice record", 9, colour=MUTED)
    _text(canvas, LEFT, y - 9 * mm, data["name"], 20, "Body-Bold", width=110 * mm)
    _text(canvas, LEFT, y - 16 * mm, data["course"], 12, width=110 * mm)
    _text(canvas, LEFT, y - 21.5 * mm, f"Course by {data['creator']}", 9, colour=MUTED, width=110 * mm)
    # The headline.
    _text(canvas, RIGHT, y - 11 * mm, f"{data['score']}%", 48, "Body-Bold", right=True)
    _text(canvas, RIGHT, y - 18 * mm, "Course score", 10, right=True)
    _text(canvas, RIGHT, y - 23 * mm, f"as at {about['as_at']:%-d %B %Y}", 9, colour=MUTED, right=True)
    _rule(canvas, y - 28 * mm)

    y = _calendar(canvas, y - 37 * mm, data, about)
    _blocks(canvas, y - 4 * mm, data["blocks"])

    fading = (f"Coverage fades: it halves {data['half_life']} days after a right answer, so scores fall without "
              "further practice. " if data["half_life"] else "Coverage in this course does not fade. ")
    notes = (
        "Mastery is the share of answers that were right. Coverage is how recently each objective has been "
        "shown. Score is the two multiplied; the course score is the mean of its blocks. Sprint points are "
        "from optional timed runs and do not count towards the score. " + fading +
        "This is a record of practice, not a qualification. The name was chosen by the account holder. "
        "Practice is not supervised, so the record does not prove who answered or what help they had."
    )
    lines = simpleSplit(notes, "Body", 7.5, RIGHT - LEFT)
    base = 12 * mm
    _rule(canvas, base + len(lines) * 3.6 * mm + 1 * mm)
    for number, line in enumerate(reversed(lines)):
        _text(canvas, LEFT, base + number * 3.6 * mm, line, 7.5, colour=MUTED)
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()
