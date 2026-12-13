"""A figure described as data, checked before anything is drawn.

The model proposes a description; code draws it, and (in time) works out answers from the same
numbers, so that figure and answer cannot disagree. Nothing here executes text: curves are
expressions read by our own parser (`practice.algebra`), and every label is held to a short plain form.
"""

import math
import re
from dataclasses import dataclass, field

from practice.algebra import expression
from practice.numerical.formula import Bad

MAX_CURVES = 4
MAX_POINTS = 8
MAX_LINES = 4
LARGEST = 1e6
POINT_LABEL = re.compile(r"[A-Za-z][A-Za-z0-9]{0,5}\Z")
# A letter or two, then perhaps a unit in brackets: "x", "t (s)", "v (m/s)".
# Units may carry the plain signs a school graph uses: "m/s²", "Ω", "µA".
AXIS_LABEL = re.compile(r"[A-Za-z]{1,3}(?: \([A-Za-z0-9/ ²³ΩµΔ°]{1,14}\))?\Z")
KEYS = {
    "figure": {"x", "y", "curves", "points", "lines"},
    "axis": {"min", "max", "label"},
    "curve": {"expr", "from", "to", "dashed", "path"},
    "point": {"x", "y", "label"},
    "line": {"x", "y"},
}


@dataclass
class Axis:
    low: float
    high: float
    label: str


@dataclass
class Curve:
    expr: str
    tree: tuple
    name: str  # the one variable it is a function of
    start: float
    end: float
    dashed: bool = False
    # Straight sections joined at these (x, y) corners, for a curve given as a path instead of an expression.
    path: tuple | None = None


@dataclass
class Point:
    x: float
    y: float
    label: str


@dataclass
class Line:
    """A dashed line across the graph: x = c (vertical) or y = c (horizontal)."""

    x: float | None = None
    y: float | None = None


@dataclass
class Figure:
    x: Axis
    y: Axis
    curves: list = field(default_factory=list)
    points: list = field(default_factory=list)
    lines: list = field(default_factory=list)


def _number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Bad(f"{what} must be a number")
    if not math.isfinite(value) or abs(value) > LARGEST:
        raise Bad(f"{what} is out of range")
    return float(value)


def _only(data, kind, what):
    if not isinstance(data, dict):
        raise Bad(f"{what} must be an object")
    extra = set(data) - KEYS[kind]
    if extra:
        raise Bad(f"{what} has unknown keys")
    return data


def _axis(data, what):
    data = _only(data, "axis", what)
    low, high = _number(data.get("min"), f"{what} min"), _number(data.get("max"), f"{what} max")
    if high <= low:
        raise Bad(f"{what} must run from a smaller to a larger number")
    label = data.get("label")
    if not isinstance(label, str) or not AXIS_LABEL.match(label):
        raise Bad(f"{what} label must be a letter, with a unit in brackets if it has one")
    return Axis(low, high, label)


MOST_CORNERS = 6


def _path(data, x):
    """A curve of straight sections through listed corners, with x always increasing."""
    corners = data.get("path")
    if not isinstance(corners, list) or not 2 <= len(corners) <= MOST_CORNERS or "expr" in data:
        raise Bad("a path needs two to six corners and no expression")
    found = []
    for corner in corners:
        if not isinstance(corner, list) or len(corner) != 2:
            raise Bad("a corner must be a pair of numbers")
        found.append((_number(corner[0], "a corner's x"), _number(corner[1], "a corner's y")))
    if any(b[0] <= a[0] for a, b in zip(found, found[1:])):
        raise Bad("a path must go steadily to the right")
    if found[0][0] < x.low or found[-1][0] > x.high:
        raise Bad("a path runs outside the graph")
    return Curve("", (), "x", found[0][0], found[-1][0], bool(data.get("dashed", False)), tuple(found))


def _curve(data, x):
    data = _only(data, "curve", "a curve")
    if "path" in data:
        return _path(data, x)
    text = data.get("expr")
    if not isinstance(text, str):
        raise Bad("a curve needs an expression")
    try:
        parsed = expression.parse(text)
    except expression.ParseError:
        raise Bad("a curve's expression cannot be read") from None
    names = expression.variables(parsed.tree)
    if len(names) > 1:
        raise Bad("a curve may have only one variable")
    start = _number(data.get("from", x.low), "a curve's start")
    end = _number(data.get("to", x.high), "a curve's end")
    if end <= start:
        raise Bad("a curve must end after it starts")
    return Curve(text, parsed.tree, next(iter(names), "x"), max(start, x.low), min(end, x.high),
                 bool(data.get("dashed", False)))


def parse(data):
    """A `Figure` from its description, or `Bad` saying what is wrong."""
    data = _only(data, "figure", "a figure")
    x, y = _axis(data.get("x"), "x axis"), _axis(data.get("y"), "y axis")
    figure = Figure(x, y)
    for name, limit, many in (("curves", MAX_CURVES, figure.curves), ("points", MAX_POINTS, figure.points),
                              ("lines", MAX_LINES, figure.lines)):
        items = data.get(name, [])
        if not isinstance(items, list) or len(items) > limit:
            raise Bad(f"a figure may have at most {limit} {name}")
        many.extend(items)
    figure.curves = [_curve(c, x) for c in figure.curves]
    if not figure.curves and not figure.points:
        raise Bad("a figure needs a curve or a point")
    points = []
    for item in figure.points:
        item = _only(item, "point", "a point")
        px, py = _number(item.get("x"), "a point's x"), _number(item.get("y"), "a point's y")
        if not (x.low <= px <= x.high and y.low <= py <= y.high):
            raise Bad("a point lies outside the graph")
        label = item.get("label")
        if not isinstance(label, str) or not POINT_LABEL.match(label):
            raise Bad("a point's label must be a short plain name")
        points.append(Point(px, py, label))
    figure.points = points
    lines = []
    for item in figure.lines:
        item = _only(item, "line", "a line")
        if (item.get("x") is None) == (item.get("y") is None):
            raise Bad("a line is either x = a number or y = a number")
        lines.append(Line(**{k: _number(v, "a line") for k, v in item.items()}))
    figure.lines = lines
    return figure


def nice_ticks(low, high, most=7):
    """Round numbers inside [low, high] at a step of 1, 2 or 5 times a power of ten."""
    span = high - low
    if span <= most and low == int(low) and high == int(high):
        # A window of whole numbers is read in whole numbers.
        return list(range(int(low), int(high) + 1))
    step = 10 ** math.floor(math.log10(span / most))
    for multiple in (1, 2, 5, 10):
        if span / (step * multiple) <= most:
            step *= multiple
            break
    first = math.ceil(low / step - 1e-9)
    count = math.floor(high / step + 1e-9) - first + 1
    return [round((first + i) * step, 10) for i in range(count)]
