"""Draw a `spec.Figure` as SVG, with a text alternative and a table of values.

The SVG carries only classes, not styles (the page's content security policy forbids inline
styles); `web/static/web/styk.css` colours them. Every number is formatted by us and every label
has been matched against a short plain pattern, so nothing needs escaping, but it is escaped anyway.
"""

import math
from dataclasses import dataclass
from html import escape

from practice.algebra import evaluate
from practice.figures import spec
from practice.numerical.formula import Bad

WIDTH, HEIGHT = 360, 270
LEFT, RIGHT, TOP, BOTTOM = 34, 22, 16, 28
SAMPLES = 360
CHAR, TEXT_HEIGHT = 7.2, 12
MOST_ROWS = 13
# Enough ticks that whole numbers up to a dozen wide each have one, so values can be read off.
MOST_X_TICKS, MOST_Y_TICKS = 13, 12
MINUS = "−"


@dataclass
class Drawn:
    svg: str
    summary: str
    # {"x": label, "y": label, "rows": [(x, [y for each curve, or None])]}
    table: dict


def number(value, digits=6):
    text = f"{0.0 if abs(value) < 1e-9 else value:.{digits}g}"
    return text.replace("-", MINUS)


def _sample(curve, x):
    """The curve's value at x, or None where it has none."""
    if curve.path:
        for (x0, y0), (x1, y1) in zip(curve.path, curve.path[1:]):
            if x0 - 1e-9 <= x <= x1 + 1e-9:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return None
    try:
        return evaluate.value(curve.tree, {curve.name: x})
    except evaluate.Undefined:
        return None


class _Frame:
    def __init__(self, figure):
        self.figure = figure
        self.left, self.right = LEFT, WIDTH - RIGHT
        self.top, self.bottom = TOP, HEIGHT - BOTTOM

    @property
    def across(self):
        """Where the x axis lies on the page: through y = 0 if that is in view, else along the foot."""
        y = self.figure.y
        return self.sy(0) if y.low < 0 < y.high else self.bottom

    @property
    def up(self):
        x = self.figure.x
        return self.sx(0) if x.low < 0 < x.high else self.left

    def sx(self, x):
        a = self.figure.x
        return self.left + (x - a.low) / (a.high - a.low) * (self.right - self.left)

    def sy(self, y):
        a = self.figure.y
        return self.bottom - (y - a.low) / (a.high - a.low) * (self.bottom - self.top)


def stretches(figure, frame, curve):
    """The curve as separate runs of page points, broken wherever it has no value or leaps (an asymptote)."""
    if curve.path:
        return [[(frame.sx(px), frame.sy(py)) for px, py in curve.path]]
    span = figure.y.high - figure.y.low
    far = 50 * (abs(figure.y.high) + abs(figure.y.low) + span)
    found, current, last = [], [], None
    for i in range(SAMPLES + 1):
        x = curve.start + (curve.end - curve.start) * i / SAMPLES
        y = _sample(curve, x)
        missing = y is None or abs(y) > far
        if missing or (last is not None and abs(y - last) > 1.5 * span):
            if len(current) > 1:
                found.append(current)
            current, last = [], None
        if missing:
            continue
        current.append((frame.sx(x), frame.sy(y)))
        last = y
    if len(current) > 1:
        found.append(current)
    return found


def _paths(figure, frame, curve):
    return " ".join("M" + " L".join(f"{px:.1f} {py:.1f}" for px, py in run) for run in stretches(figure, frame, curve))


def _boxes_overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _place_labels(figure, frame):
    """Put each point's label beside it where nothing else is, or refuse: never overlapping text."""
    taken = [(frame.sx(p.x) - 5, frame.sy(p.y) - 5, frame.sx(p.x) + 5, frame.sy(p.y) + 5) for p in figure.points]
    # The axes and their names are in the way too.
    taken += [(frame.left, frame.across - 3, frame.right + 6, frame.across + 3),
              (frame.up - 3, frame.top - 6, frame.up + 3, frame.bottom),
              (frame.right + 6 - CHAR * len(figure.x.label), frame.across - 20, frame.right + 6, frame.across - 6),
              (frame.up + 8, frame.top - 2, frame.up + 8 + CHAR * len(figure.y.label), frame.top + 12)]
    placed = []
    for point in figure.points:
        px, py = frame.sx(point.x), frame.sy(point.y)
        width = CHAR * len(point.label)
        for dx, dy, anchor in ((7, -7, "start"), (-7, -7, "end"), (7, 15, "start"), (-7, 15, "end")):
            left = px + dx if anchor == "start" else px + dx - width
            box = (left, py + dy - TEXT_HEIGHT + 2, left + width, py + dy + 3)
            inside = box[0] >= 0 and box[2] <= WIDTH and box[1] >= 0 and box[3] <= HEIGHT
            if inside and not any(_boxes_overlap(box, other) for other in taken):
                taken.append(box)
                placed.append((point.label, px + dx, py + dy, anchor))
                break
        else:
            raise Bad("the labels of the points would overlap")
    return placed


def _axes(figure, frame, parts):
    x, y = figure.x, figure.y
    across, up = frame.across, frame.up
    for t in spec.nice_ticks(x.low, x.high, MOST_X_TICKS):
        parts.append(f'<line class="fig-grid" x1="{frame.sx(t):.1f}" y1="{frame.top}" x2="{frame.sx(t):.1f}" y2="{frame.bottom}"/>')
        if abs(t) > 1e-9 or across == frame.bottom:
            parts.append(f'<text class="fig-tick" x="{frame.sx(t):.1f}" y="{across + 14:.1f}" text-anchor="middle">{number(t)}</text>')
    for t in spec.nice_ticks(y.low, y.high, MOST_Y_TICKS):
        parts.append(f'<line class="fig-grid" x1="{frame.left}" y1="{frame.sy(t):.1f}" x2="{frame.right}" y2="{frame.sy(t):.1f}"/>')
        if abs(t) > 1e-9 or up == frame.left:
            parts.append(f'<text class="fig-tick" x="{up - 5:.1f}" y="{frame.sy(t) + 4:.1f}" text-anchor="end">{number(t)}</text>')
    if across != frame.bottom and up != frame.left:
        parts.append(f'<text class="fig-tick" x="{up - 5:.1f}" y="{across + 14:.1f}" text-anchor="end">O</text>')
    parts.append(f'<line class="fig-axis" x1="{frame.left}" y1="{across:.1f}" x2="{frame.right}" y2="{across:.1f}"/>')
    parts.append(f'<line class="fig-axis" x1="{up:.1f}" y1="{frame.bottom}" x2="{up:.1f}" y2="{frame.top}"/>')
    r, t = frame.right, frame.top
    parts.append(f'<path class="fig-arrow" d="M{r + 6} {across:.1f} L{r - 2} {across - 3.5:.1f} L{r - 2} {across + 3.5:.1f} Z"/>')
    parts.append(f'<path class="fig-arrow" d="M{up:.1f} {t - 6} L{up - 3.5:.1f} {t + 2} L{up + 3.5:.1f} {t + 2} Z"/>')
    parts.append(f'<text class="fig-name" x="{r + 6}" y="{across - 8:.1f}" text-anchor="end">{escape(x.label)}</text>')
    parts.append(f'<text class="fig-name" x="{up + 8:.1f}" y="{t + 9}" text-anchor="start">{escape(y.label)}</text>')


def _table(figure):
    ticks = spec.nice_ticks(figure.x.low, figure.x.high)
    if len(ticks) > MOST_ROWS:
        ticks = ticks[:: math.ceil(len(ticks) / MOST_ROWS)]
    rows = []
    for t in ticks:
        values = []
        for curve in figure.curves:
            y = _sample(curve, t) if curve.start - 1e-9 <= t <= curve.end + 1e-9 else None
            values.append(None if y is None else (0.0 if abs(y) < 1e-9 else y))
        rows.append((t, values))
    return {"x": figure.x.label, "y": figure.y.label, "rows": rows}


def _values(table):
    """The table as a sentence, for a figure that has no table beside it."""
    words = []
    for x, values in table["rows"]:
        shown = [f"{table['y']} = {number(v, 3)}" if v is not None else "no value" for v in values]
        words.append(f"{table['x']} = {number(x)}: " + ("; ".join(shown) if len(shown) > 1 else shown[0]))
    return " Values: " + ", ".join(words) + "."


def _path_words(curve, label):
    label = label.split(" (")[0]
    sections = len(curve.path) - 1
    return ("A straight line is drawn" if sections == 1 else f"A line of {sections} straight sections is drawn") + (
        f", from {label} = {number(curve.start)} to {label} = {number(curve.end)}.")


def _summary(figure, table=None):
    """What can be seen. With `table`, the values are given here, as no table is shown beside the figure."""
    text = (f"A graph of {figure.y.label} against {figure.x.label}, with {figure.x.label} from "
            f"{number(figure.x.low)} to {number(figure.x.high)} and {figure.y.label} from "
            f"{number(figure.y.low)} to {number(figure.y.high)}.")
    if figure.curves and all(c.path for c in figure.curves):
        text += " " + " ".join(_path_words(c, figure.x.label) for c in figure.curves)
    elif figure.curves:
        text += f" {'One curve is' if len(figure.curves) == 1 else f'{len(figure.curves)} curves are'} drawn."
    if figure.points:
        text += " Marked points: " + ", ".join(
            f"{p.label} at ({number(p.x)}, {number(p.y)})" for p in figure.points) + "."
    for line in figure.lines:
        text += (f" A dashed line at {figure.x.label} = {number(line.x)}." if line.x is not None
                 else f" A dashed line at {figure.y.label} = {number(line.y)}.")
    return text + (_values(table) if table else " A table of values is given.")


def draw(data, uid="f", compact=False, title="Graph"):
    """Draw a figure given as data. `uid` keeps element ids apart when a page shows several.

    `compact` is for a figure inside an answer option, where a table of values cannot go: the values
    are part of its description instead. `title` is what a screen reader calls it.
    """
    figure = spec.parse(data)
    frame = _Frame(figure)
    table = _table(figure)
    summary = _summary(figure, table if compact else None)
    clip = f"{uid}-clip"
    parts = [f'<svg class="fig" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
             f'aria-labelledby="{uid}-t {uid}-d">',
             f'<title id="{uid}-t">{escape(title)}</title>', f'<desc id="{uid}-d">{escape(summary)}</desc>',
             f'<clipPath id="{clip}"><rect x="{frame.left}" y="{frame.top}" width="{frame.right - frame.left}" '
             f'height="{frame.bottom - frame.top}"/></clipPath>']
    _axes(figure, frame, parts)
    for line in figure.lines:
        if line.x is not None:
            at = frame.sx(line.x)
            parts.append(f'<line class="fig-dash" x1="{at:.1f}" y1="{frame.top}" x2="{at:.1f}" y2="{frame.bottom}"/>')
        else:
            at = frame.sy(line.y)
            parts.append(f'<line class="fig-dash" x1="{frame.left}" y1="{at:.1f}" x2="{frame.right}" y2="{at:.1f}"/>')
    for curve in figure.curves:
        kind = "fig-curve fig-alt" if curve.dashed else "fig-curve"
        parts.append(f'<path class="{kind}" clip-path="url(#{clip})" d="{_paths(figure, frame, curve)}"/>')
    for point in figure.points:
        parts.append(f'<circle class="fig-point" cx="{frame.sx(point.x):.1f}" cy="{frame.sy(point.y):.1f}" r="3.5"/>')
    for label, x, y, anchor in _place_labels(figure, frame):
        parts.append(f'<text class="fig-label" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{escape(label)}</text>')
    parts.append("</svg>")
    return Drawn("".join(parts), summary, table)
