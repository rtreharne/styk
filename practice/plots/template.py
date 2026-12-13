"""A physics line graph: a straight line or joined straight sections, and one thing to find from it.

The model gives the setting in words, the two quantities on the axes (symbol, unit, kind and the largest
value shown), the shape, and what to find (the gradient, its reciprocal, or the area under the graph) with
the unit of the result. Code chooses the corners, draws the graph, works out the key exactly from the same
corners, writes the wording of the question and solution, and makes the wrong options from named mistakes.
"""

import math
import random
import re
from dataclasses import dataclass
from fractions import Fraction

from courses.templatetags.richtext import maths_problem
from drafting.science import plain_maths
from practice.figures import spec
from practice.figures.draw import draw as draw_figure
from practice.figures.draw import MOST_X_TICKS, MOST_Y_TICKS
from practice.numerical.formula import Bad
from practice.numerical.template import _plausible, check_text, number, quantity
from practice.numerical.units import KINDS, UNITS

ENGINE = "plot"
ASKS = ("gradient", "inverse_gradient", "area")
SHAPES = ("line", "sections")
SLOPES = ("up", "down", "either")
SYMBOL = re.compile(r"[A-Za-z]{1,2}\Z")
# Plain words only: no digits, symbols or LaTeX, so no number or sign can be slipped in.
NAME = re.compile(r"[a-z][a-z ]{1,30}\Z")
PHRASE = re.compile(r"[A-Za-z][A-Za-z ,'-]{4,90}\Z")
CONTEXT = re.compile(r"[A-Za-z][A-Za-z ,.'()-]{9,260}\Z")
# Joined sections are drawn from random corners, so words about stages or how the motion changes would
# often contradict the graph. The question names the interval itself.
STAGES = re.compile(
    r"\b(?:first|second|third|final|last|next|stage|stages|section|sections|part|phase|leg|then|while|"
    r"speeding|slowing|speeds|slows|steady|steadily|constant|constantly|rest|stops?|starts?|begins?|ends?|"
    r"increasing|decreasing|rises|falls|climbs|drops|finally|initially|before|after|during)\b", re.IGNORECASE)
FEWEST_VERSIONS = 8
MOST_TRIES = 600
# A line must be big enough to read: at least this share of each axis.
MIN_RUN, MIN_RISE, MIN_SECTION = Fraction(2, 5), Fraction(3, 10), Fraction(1, 5)


class Skip(Exception):
    """These corners make no good question."""


@dataclass
class Axis:
    name: str
    symbol: str
    unit: str
    kind: str
    top: Fraction
    ticks: list

    @property
    def factor(self):
        return Fraction(repr(UNITS[self.unit][0]))

    @property
    def label(self):
        return f"{self.symbol} ({plain_unit(self.unit)})"


def plain_unit(unit):
    """A unit as a school graph writes it on an axis ("m/s²"), or Bad if it cannot be."""
    latex = UNITS[unit][2].replace(r"\,", " ").replace(r"\mu ", "µ").replace(r"\mu", "µ").replace(r"\Omega", "Ω")
    if "\\" in latex or not latex:
        raise Bad("a unit that cannot be written on an axis")
    above, below = [], []
    for token in latex.split():
        base, _, power = token.partition("^")
        power = int(power.strip("{}")) if power else 1
        shown = base + {1: "", 2: "²", 3: "³"}.get(abs(power), f"^{abs(power)}")
        (below if power < 0 else above).append(shown)
    text = " ".join(above) if above else "1"
    return text + ("/" + " ".join(below) if below else "")


def _dimension(unit):
    return UNITS[unit][1]


def _combine(a, b, sign):
    return tuple(p + sign * q for p, q in zip(a, b))


def _axis(data, what):
    if not isinstance(data, dict) or set(data) != {"name", "symbol", "unit", "kind", "max"}:
        raise Bad(f"{what} axis is not described properly")
    if not NAME.match(data["name"]) or not SYMBOL.match(data["symbol"]):
        raise Bad(f"the name or symbol of the {what} axis is not plain")
    if data["unit"] not in UNITS or not data["unit"] or data["kind"] not in KINDS:
        raise Bad("unknown unit or kind of quantity")
    if UNITS[data["unit"]][1] != KINDS[data["kind"]][0]:
        raise Bad("unit does not suit the kind of quantity")
    top = data["max"]
    if isinstance(top, bool) or not isinstance(top, (int, float)) or not math.isfinite(top) or top <= 0:
        raise Bad("an axis must run up to a positive number")
    plain_unit(data["unit"])
    ticks = spec.nice_ticks(0, top, MOST_X_TICKS if what == "x" else MOST_Y_TICKS)
    if len(ticks) < 5 or abs(ticks[-1] - top) > 1e-9 * top:
        raise Bad("the largest value on an axis must be a round number with at least five grid lines")
    axis = Axis(data["name"], data["symbol"], data["unit"], data["kind"], Fraction(repr(float(top))),
                [Fraction(repr(float(t))) for t in ticks])
    if not _plausible(float(axis.top) * UNITS[axis.unit][0], axis.kind):
        raise Bad(f"implausible size for a {axis.kind.replace('_', ' ')}")
    return axis


class Template:
    def __init__(self, data):
        self.data = data
        if data.get("ask") not in ASKS or data.get("shape") not in SHAPES or data.get("slope") not in SLOPES:
            raise Bad("an unknown kind of graph question")
        self.x, self.y = _axis(data["x"], "x"), _axis(data["y"], "y")
        if self.x.symbol == self.y.symbol:
            raise Bad("both axes have the same symbol")
        if data["through_origin"] and (data["slope"] == "down" or data["shape"] != "line"):
            raise Bad("only a rising straight line can start at the origin")
        result = data["result"]
        if not isinstance(result, dict) or set(result) != {"phrase", "unit", "kind"}:
            raise Bad("the result is not described properly")
        if result["unit"] not in UNITS or not result["unit"] or result["kind"] not in KINDS \
                or UNITS[result["unit"]][1] != KINDS[result["kind"]][0]:
            raise Bad("unknown unit or kind of quantity")
        x, y = self.x, self.y
        wanted, factor = {
            "gradient": (_combine(_dimension(y.unit), _dimension(x.unit), -1), y.factor / x.factor),
            "inverse_gradient": (_combine(_dimension(x.unit), _dimension(y.unit), -1), x.factor / y.factor),
            "area": (_combine(_dimension(y.unit), _dimension(x.unit), 1), y.factor * x.factor),
        }[data["ask"]]
        if _dimension(result["unit"]) != wanted:
            raise Bad("the result's unit does not match what the graph gives")
        if Fraction(repr(UNITS[result["unit"]][0])) != factor:
            raise Bad("the result's unit needs a conversion from the axes' units")
        for text, pattern, what in ((result["phrase"], PHRASE, "what is asked"), (data["context"], CONTEXT, "the setting")):
            if not pattern.match(text) or re.search(r"graph|figure|diagram|notes", text, re.I):
                raise Bad(f"{what} must be plain words, with no numbers or mention of a graph")
            check_text(text)
            if data["shape"] == "sections" and STAGES.search(text):
                raise Bad(f"{what} must not describe stages or how the motion changes when the graph has "
                          "joined sections: the question names the interval")
        self.result = result

    # -- corners -----------------------------------------------------------------------------

    def _cut(self, ticks, low, high):
        return [t for t in ticks if low <= t <= high]

    def corners(self, rng):
        """The corners of the line, as (x, y) in the axes' units. Skip if these make no good graph."""
        X, Y = self.x.ticks, self.y.ticks
        top_x, top_y = self.x.top, self.y.top
        origin = self.data["through_origin"]
        if self.data["shape"] == "line":
            x0 = Fraction(0) if origin else rng.choice(self._cut(X, 0, top_x / 3))
            x1 = rng.choice(self._cut(X, x0 + top_x * MIN_RUN, top_x))
            direction = self.data["slope"] if self.data["slope"] != "either" else rng.choice(["up", "down"])
            if origin:
                y0 = Fraction(0)
            elif direction == "up":
                y0 = rng.choice(self._cut(Y, 0, top_y / 2))
            else:
                y0 = rng.choice(self._cut(Y, top_y * MIN_RISE, top_y))
            if direction == "up":
                y1 = rng.choice(self._cut(Y, y0 + top_y * MIN_RISE, top_y))
            else:
                y1 = rng.choice(self._cut(Y, 0, y0 - top_y * MIN_RISE))
            return [(x0, y0), (x1, y1)]
        sections = rng.choice([2, 3])
        xs = [Fraction(0)] + sorted(rng.sample(X[1:], sections))
        if any(b - a < top_x * MIN_SECTION for a, b in zip(xs, xs[1:])):
            raise Skip
        ys = [rng.choice(Y) for _ in xs]
        steps = [b - a for a, b in zip(ys, ys[1:])]
        if self.data["slope"] == "up" and any(s < 0 for s in steps) or self.data["slope"] == "down" and any(s > 0 for s in steps):
            raise Skip
        if all(s == 0 for s in steps) or any(a == b for a, b in zip(steps, steps[1:])):
            raise Skip
        return list(zip(xs, ys))

    # -- reading the corners -----------------------------------------------------------------

    @staticmethod
    def at(corners, x):
        for (x0, y0), (x1, y1) in zip(corners, corners[1:]):
            if x0 <= x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        raise Skip

    def readable(self, corners):
        """Places the student can read exactly: grid lines where the line crosses a grid intersection."""
        wanted = set(self.y.ticks)
        found = [x for x in self.x.ticks if corners[0][0] <= x <= corners[-1][0] and self.at(corners, x) in wanted]
        return sorted(set(found) | {x for x, _ in corners})

    def area(self, corners, a, b):
        cuts = [a] + [x for x, _ in corners if a < x < b] + [b]
        return sum((self.at(corners, p) + self.at(corners, q)) * (q - p) / 2 for p, q in zip(cuts, cuts[1:])), cuts

    def span(self, corners, rng):
        """The interval (a, b) to ask about."""
        places = self.readable(corners)
        if self.data["ask"] == "area":
            pairs = [(a, b) for a in places for b in places if b - a >= self.x.top / 4]
        elif self.data["shape"] == "line":
            return corners[0][0], corners[-1][0]
        else:
            pairs = []
            for (x0, _), (x1, _) in zip(corners, corners[1:]):
                inside = [p for p in places if x0 <= p <= x1]
                pairs += [(a, b) for a in inside for b in inside if b - a >= (x1 - x0) / 2
                          and self.at(corners, a) != self.at(corners, b)]
        if not pairs:
            raise Skip
        return rng.choice(pairs)

    # -- one question ------------------------------------------------------------------------

    def build(self, rng):
        corners = self.corners(rng)
        a, b = self.span(corners, rng)
        x, y = self.x, self.y
        ya, yb = self.at(corners, a), self.at(corners, b)
        dx, dy = b - a, yb - ya
        area = self.area(corners, a, b)[0]
        key = {"gradient": dy / dx, "inverse_gradient": dx / dy if dy else None, "area": area}[self.data["ask"]]
        if not key:
            raise Skip
        answer = _exact(key)
        if not _plausible(float(key) * UNITS[self.result["unit"]][0], self.result["kind"]):
            raise Skip
        figure = {"x": {"min": 0, "max": float(x.top), "label": x.label},
                  "y": {"min": 0, "max": float(y.top), "label": y.label},
                  "curves": [{"path": [[float(px), float(py)] for px, py in corners]}]}
        mistakes = self.mistakes(corners, a, b, ya, yb, key, area)
        stem = self.stem(a, b)
        return {"question": stem, "solution": self.solution(corners, a, b, ya, yb, key), "figure": figure,
                "answer": answer, "shown_answer": "$" + quantity(answer, self.result["unit"], 3) + "$",
                "mistakes": [{"value": float(v), "why": why, "answer": "$" + quantity(float(v), self.result["unit"], 3) + "$"}
                             for v, why in mistakes if v]}

    # -- words -------------------------------------------------------------------------------

    def _at(self, axis, value):
        return f"${axis.symbol} = {quantity(float(value), axis.unit, 6)}$"

    def _value(self, axis, value):
        return quantity(float(value), axis.unit, 6)

    def stem(self, a, b):
        x, y, ask = self.x, self.y, self.data["ask"]
        span = ""
        if ask == "area" or self.data["shape"] == "sections":
            span = f" between {self._at(x, a)} and {self._at(x, b)}"
        return (f"{self.data['context'].strip()} The graph shows how the {y.name} varies with the {x.name}. "
                f"What is {self.result['phrase']}{span}?")

    def solution(self, corners, a, b, ya, yb, key):
        x, y, ask = self.x, self.y, self.data["ask"]
        unit = self.result["unit"]
        reads = (f"At {self._at(x, a)} the graph shows {self._at(y, ya)}, and at {self._at(x, b)} it shows "
                 f"{self._at(y, yb)}.")
        end = quantity(float(key), unit, 3)
        if ask == "area":
            cuts = self.area(corners, a, b)[1]
            terms = " + ".join(
                rf"\tfrac12 \times ({number(float(self.at(corners, p)))} + {number(float(self.at(corners, q)))}) "
                rf"\times {number(float(q - p))}" for p, q in zip(cuts, cuts[1:]))
            return (f"The area under a straight section is the average of its two heights times its width. {reads}\n\n"
                    f"$${terms} = {end}$$")
        gradient = ask == "gradient"
        top, bottom = (y, x) if gradient else (x, y)
        (n1, n0), (d1, d0) = ((yb, ya), (b, a)) if gradient else ((b, a), (yb, ya))
        name = "gradient" if gradient else f"change in ${x.symbol}$ divided by the change in ${y.symbol}$ (the gradient turned upside down)"
        ratio = rf"\frac{{\Delta {top.symbol}}}{{\Delta {bottom.symbol}}}"
        return (f"The {name} is ${ratio}$. {reads}\n\n"
                rf"$${ratio} = \frac{{{number(float(n1))} - {number(float(n0))}}}{{{number(float(d1))} - {number(float(d0))}}} = {end}$$")

    def mistakes(self, corners, a, b, ya, yb, key, area):
        x, y = self.x, self.y
        s, t = y.symbol, x.symbol
        dx, dy = b - a, yb - ya
        top = max(self.at(corners, p) for p in self.readable(corners) if a <= p <= b)
        found = []
        ask = self.data["ask"]
        if ask == "gradient":
            found += [(dx / dy if dy else None, f"You divided the change in ${t}$ by the change in ${s}$, the wrong way up."),
                      (yb / b if b else None, f"You divided the last value of ${s}$ by the last value of ${t}$ instead of using the changes "
                       "between the two ends. That only works for a line through the origin."),
                      (dy, f"You found the change in ${s}$ but did not divide by the change in ${t}$."),
                      (area, "You found the area under the graph, not its gradient.")]
        elif ask == "inverse_gradient":
            found += [(dy / dx, "That is the gradient. This question asks for the change in "
                       f"${t}$ divided by the change in ${s}$, the other way up."),
                      (b / yb if yb else None, f"You divided the last value of ${t}$ by the last value of ${s}$ instead of using the changes "
                       "between the two ends. That only works for a line through the origin."),
                      (dx, f"You found the change in ${t}$ but did not divide by the change in ${s}$."),
                      (dy, f"You found the change in ${s}$ but did not use it to divide the change in ${t}$.")]
        else:
            found += [(top * dx, "You multiplied the width by the greatest height, as if the shape were a rectangle."),
                      (yb * dx, f"You used the last value of ${s}$ as the height all the way along."),
                      (yb * dx / 2, "You treated the shape as a triangle with the last value as its height, "
                       "which only suits a line that starts at zero."),
                      (area * 2, "You forgot to halve: the area of a trapezium is the average of its two heights times its width."),
                      (dy / dx, "You found the gradient, not the area.")]
        return [(v, why) for v, why in found if v and v != key]


def _exact(value):
    """The key as a number, which must be exact in three significant figures."""
    shown = f"{float(value):.3g}"
    if Fraction(shown) != value:
        raise Skip
    return float(shown)


def _problem(version):
    texts = [version["question"], version["solution"], *(m["why"] for m in version["mistakes"])]
    return maths_problem(*texts) or next(filter(None, (plain_maths(t) for t in texts)), None)


def versions_of(data, limit, seed=1):
    """Up to `limit` different good versions, in a fixed order for this seed. Raises Bad."""
    template = Template(data)
    rng = random.Random(seed)
    found, seen = [], set()
    for _ in range(MOST_TRIES):
        try:
            version = template.build(rng)
            options_of(data, version, random.Random(0))
            draw_figure(version["figure"])
        except (Skip, Bad):
            continue
        if _problem(version):
            continue
        identity = (version["question"], repr(version["figure"]))
        if identity in seen:
            continue
        seen.add(identity)
        found.append(version)
        if len(found) >= limit:
            break
    return found


def sample(data, count=3, seed=1):
    found = versions_of(data, max(FEWEST_VERSIONS, count), seed)
    if len(found) < FEWEST_VERSIONS:
        raise Bad("too few good questions can be made from it")
    return found[:count]


def draw(data, count, seed=None):
    found = versions_of(data, count * 2)
    if len(found) < min(count, FEWEST_VERSIONS):
        raise Bad("too few good questions can be made from it")
    random.Random(seed).shuffle(found)
    return found[:count]


MOST_APART = 1_000


def options_of(data, version, rng):
    """Four options, the key and wrong ones from named mistakes, then near misses. Skip if there are fewer."""
    unit, answer = data["result"]["unit"], version["answer"]

    def shown(value):
        return "$" + quantity(value, unit, 3) + "$"

    options, values = [{"text": shown(answer), "correct": True}], [answer]

    def offer(value, why=""):
        if len(options) == 4 or not value or not math.isfinite(value):
            return
        if not abs(answer) / MOST_APART <= abs(value) <= abs(answer) * MOST_APART:
            return
        if any(abs(value - other) <= 0.04 * abs(other) for other in values) or shown(value) in (o["text"] for o in options):
            return
        values.append(value)
        options.append({"text": shown(value), "correct": False, **({"why": why} if why else {})})

    for mistake in version["mistakes"]:
        offer(mistake["value"], mistake["why"])
    for factors in ((2, 0.5, 1.5, 0.75), (10, 0.1, 4, 0.25)):
        for factor in rng.sample(factors, len(factors)):
            offer(answer * factor)
    if len(options) < 4:
        raise Skip
    return options


def options_for(data, version, rng=None):
    return options_of(data, version, rng or random)


def describe(data):
    ask = {"gradient": "its gradient", "inverse_gradient": "the reciprocal of its gradient", "area": "the area under it"}
    return (f"Graph: {data['y']['name']} against {data['x']['name']}, "
            f"{'a straight line' if data['shape'] == 'line' else 'joined straight sections'}; find {ask[data['ask']]}")
