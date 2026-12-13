"""Draw a figure for a printed page, as vector shapes, from the same description and layout as the SVG."""

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, PolyLine, String
from reportlab.lib.colors import Color, black

from practice.figures import spec
from practice.figures.draw import (HEIGHT, MOST_X_TICKS, MOST_Y_TICKS, WIDTH, _Frame, _place_labels, number,
                                   stretches)

GRID = Color(0.82, 0.82, 0.82)
MUTED = Color(0.35, 0.35, 0.35)


def _clipped(run, frame):
    """The parts of a run of page points that lie inside the plotting area (Liang-Barsky on each segment)."""
    box = (frame.left, frame.top, frame.right, frame.bottom)
    pieces, current = [], []
    for (x0, y0), (x1, y1) in zip(run, run[1:]):
        t0, t1, dx, dy = 0.0, 1.0, x1 - x0, y1 - y0
        for p, q in ((-dx, x0 - box[0]), (dx, box[2] - x0), (-dy, y0 - box[1]), (dy, box[3] - y0)):
            if p == 0:
                if q < 0:
                    t0, t1 = 1.0, 0.0
                continue
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
        if t0 >= t1:
            if len(current) > 1:
                pieces.append(current)
            current = []
            continue
        start, end = (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)
        if current and (abs(current[-1][0] - start[0]) > 1e-6 or abs(current[-1][1] - start[1]) > 1e-6):
            pieces.append(current)
            current = []
        current = current or [start]
        current.append(end)
        if t1 < 1.0:
            pieces.append(current)
            current = []
    if len(current) > 1:
        pieces.append(current)
    return pieces


def drawing(data, width, font="Helvetica", bold="Helvetica-Bold"):
    """A `Drawing` `width` points wide. `font` must have the letters of the axis labels."""
    figure = spec.parse(data)
    frame = _Frame(figure)
    scale = width / WIDTH
    sheet = Drawing(width, HEIGHT * scale)
    shapes = []

    def up(y):
        return HEIGHT - y

    def line(x1, y1, x2, y2, colour=black, thickness=0.6, dash=None):
        shapes.append(Line(x1, up(y1), x2, up(y2), strokeColor=colour, strokeWidth=thickness, strokeDashArray=dash))

    def text(x, y, words, anchor="start", size=10.5, name=font, colour=black):
        shapes.append(String(x, up(y), words, fontName=name, fontSize=size, fillColor=colour, textAnchor=anchor))

    across, upward = frame.across, frame.up
    for t in spec.nice_ticks(figure.x.low, figure.x.high, MOST_X_TICKS):
        line(frame.sx(t), frame.top, frame.sx(t), frame.bottom, GRID, 0.5)
        if abs(t) > 1e-9 or across == frame.bottom:
            text(frame.sx(t), across + 14, number(t), "middle", colour=MUTED)
    for t in spec.nice_ticks(figure.y.low, figure.y.high, MOST_Y_TICKS):
        line(frame.left, frame.sy(t), frame.right, frame.sy(t), GRID, 0.5)
        if abs(t) > 1e-9 or upward == frame.left:
            text(upward - 5, frame.sy(t) + 4, number(t), "end", colour=MUTED)
    if across != frame.bottom and upward != frame.left:
        text(upward - 5, across + 14, "O", "end", colour=MUTED)
    for line_ in figure.lines:
        if line_.x is not None:
            line(frame.sx(line_.x), frame.top, frame.sx(line_.x), frame.bottom, MUTED, 0.7, [3, 3])
        else:
            line(frame.left, frame.sy(line_.y), frame.right, frame.sy(line_.y), MUTED, 0.7, [3, 3])
    line(frame.left, across, frame.right, across, thickness=1)
    line(upward, frame.bottom, upward, frame.top, thickness=1)
    r, t = frame.right, frame.top
    for points in ([(r + 6, across), (r - 2, across - 3.5), (r - 2, across + 3.5)],
                   [(upward, t - 6), (upward - 3.5, t + 2), (upward + 3.5, t + 2)]):
        shapes.append(Polygon([c for x, y in points for c in (x, up(y))], fillColor=black, strokeColor=black, strokeWidth=0))
    text(r + 6, across - 8, figure.x.label, "end", 12)
    text(upward + 8, t + 9, figure.y.label, "start", 12)
    for curve in figure.curves:
        for run in (piece for whole in stretches(figure, frame, curve) for piece in _clipped(whole, frame)):
            shapes.append(PolyLine([c for x, y in run for c in (x, up(y))], strokeColor=black, strokeWidth=1.6,
                                   strokeDashArray=[7, 4] if curve.dashed else None, strokeLineJoin=1))
    for point in figure.points:
        shapes.append(Circle(frame.sx(point.x), up(frame.sy(point.y)), 3.2, fillColor=Color(1, 1, 1),
                             strokeColor=black, strokeWidth=1.2))
    for label, x, y, anchor in _place_labels(figure, frame):
        text(x, y, label, anchor, 12, bold)
    for shape in shapes:
        sheet.add(shape)
    sheet.scale(scale, scale)
    return sheet
