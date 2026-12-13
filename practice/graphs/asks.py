"""The questions asked about a graph. Code writes every word, works out every answer from the curve's
own text, and draws every option: the model never supplies a number a student is marked against.

Each function takes a `Curve` and returns a question, or raises `Skip` when these numbers make a poor one.
Wrong options are mistakes code can name exactly, so each one's explanation is true of that option.
"""

from dataclasses import dataclass
from fractions import Fraction

from practice.algebra.evaluate import equivalent
from practice.algebra.template import _mutations
from practice.graphs import functions as fn
from practice.graphs.functions import Skip
from practice.numerical.formula import Bad

WRONG_OPTIONS = 3


@dataclass
class Curve:
    text: str
    tree: tuple

    @classmethod
    def of(cls, text):
        return cls(text, fn.read(text))


@dataclass
class Question:
    stem: str
    solution: str
    options: list  # [{"text", "correct", "why", "figure"?}]
    figure: dict | None = None


def _num(n):
    n = int(n)
    return f"{n}" if n >= 0 else f"-{-n}"


def _list(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _roots(values):
    return _list([f"$x = {_num(v)}$" for v in sorted(values)])


def _point(x, y):
    return f"$({_num(x)}, {_num(y)})$"


def _options(key, wrong):
    """The right option and three wrong ones, as [(text, why)] in a fixed order. Skip if there are too few."""
    chosen, seen = [], {key[0]}
    for text, why in wrong:
        if text not in seen:
            seen.add(text)
            chosen.append((text, why))
    if len(chosen) < WRONG_OPTIONS:
        raise Skip
    return [{"text": key[0], "correct": True, "why": ""}] + [
        {"text": text, "correct": False, "why": why} for text, why in chosen[:WRONG_OPTIONS]]


def roots(curve):
    rat = fn.ratio(curve.tree)
    found, stops = fn.zeros(rat), fn.breaks(rat)
    if not 1 <= len(found) <= 3:
        raise Skip
    win = fn.window([curve.tree], xs=found + stops)
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    start = fn.at(rat, 0)
    wrong = [(_roots([-r for r in found]), "The signs are the wrong way round: a crossing to the right of the origin "
                                          "is at a positive value of $x$, and one to the left is at a negative value.")]
    if start is not None and start.denominator == 1 and start != 0:
        wrong.append((_roots([int(start)]), "That is where the curve crosses the $y$-axis, not the $x$-axis."))
    wrong += [(_roots([s]), "That is a vertical asymptote: the curve gets close to the line but never reaches it.")
              for s in stops]
    for shift in (1, -1):
        wrong.append((_roots([r + shift for r in found]),
                      "Each crossing has been read one unit out: count the units from the origin to the crossing."))
    return Question(
        "The graph of a function is shown. At which values of $x$ does the curve cross the $x$-axis?",
        f"The curve crosses the $x$-axis where $y = 0$. Reading along the axis, that is at {_roots(found)}.",
        _options((_roots(found), ""), wrong), fn.figure(curve.text, win))


def y_intercept(curve):
    rat = fn.ratio(curve.tree)
    start = fn.at(rat, 0)
    if start is None or start.denominator != 1 or start == 0:
        raise Skip
    c, found, stops = int(start), fn.zeros(rat), fn.breaks(rat)
    win = fn.window([curve.tree], xs=found + stops, ys=[c])
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    wrong = [(_point(c, 0), "The coordinates are the wrong way round: a point on the $y$-axis has $x = 0$."),
             (_point(0, -c), "The sign is wrong: look above or below the $x$-axis."),
             (_point(0, c + 1), "The curve has been read one square too high."),
             (_point(0, c - 1), "The curve has been read one square too low.")]
    if found:
        wrong.insert(1, (_point(found[0], 0), "That is where the curve crosses the $x$-axis, not the $y$-axis."))
    return Question(
        "At which point does the curve cross the $y$-axis?",
        f"The curve crosses the $y$-axis where $x = 0$. Reading up the axis, that is the point {_point(0, c)}.",
        _options((_point(0, c), ""), wrong), fn.figure(curve.text, win))


def turning_point(curve):
    points = fn.stationary(curve.tree)
    if len(points) != 1:
        raise Skip
    h, k = points[0]
    rat = fn.ratio(curve.tree)
    if rat.den.degree(fn.X) or rat.num.degree(fn.X) != 2:
        raise Skip
    lowest = fn.call(curve.tree, h + 1) > k
    win = fn.window([curve.tree], xs=[h] + fn.zeros(rat), ys=[k])
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    word = "minimum" if lowest else "maximum"
    wrong = [(_point(k, h), "The coordinates are the wrong way round: the first is the value of $x$, read along the axis."),
             (_point(-h, k), "The sign of the $x$-coordinate is wrong: check which side of the $y$-axis the point is on."),
             (_point(h, -k), "The sign of the $y$-coordinate is wrong: check whether the point is above or below the $x$-axis."),
             (_point(-h, -k), "Both signs are wrong: check which side of each axis the point is on.")]
    return Question(
        f"What are the coordinates of the {word} point of the curve?",
        f"The {word} point is where the curve turns, which is at {_point(h, k)}.",
        _options((_point(h, k), ""), wrong), fn.figure(curve.text, win))


def asymptote(curve):
    rat = fn.ratio(curve.tree)
    stops = fn.breaks(rat)
    if len(stops) != 1 or not rat.num.t:
        raise Skip
    b = stops[0]
    win = fn.window([curve.tree], xs=[b] + fn.zeros(rat))
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    top, bottom = fn._coefficients(rat.num), fn._coefficients(rat.den)
    top, bottom = top[: len(top) - next((i for i, c in enumerate(reversed(top)) if c), 0)], bottom[
        : len(bottom) - next((i for i, c in enumerate(reversed(bottom)) if c), 0)]
    level = None
    if len(top) <= len(bottom):
        ratio_ = Fraction(0) if len(top) < len(bottom) else top[-1] / bottom[-1]
        level = int(ratio_) if ratio_.denominator == 1 else None

    def line(axis, v):
        return f"${axis} = {_num(v)}$"

    wrong = [(line("x", -b), "The sign is wrong: the line is on the other side of the $y$-axis."),
             (line("y", b), "An equation of the form $y = a$ is a horizontal line, but the curve climbs or falls steeply "
                            "beside a vertical one.")]
    if level is not None:
        wrong.insert(0, (line("y", level), "That is the line the curve levels off towards: the question asks for the "
                                           "vertical asymptote, which the curve rises or falls beside."))
    wrong += [(line("x", b + 1), "The line has been read one unit too far right: count from the origin carefully."),
              (line("x", b - 1), "The line has been read one unit too far left: count from the origin carefully.")]
    return Question(
        "Which line is the vertical asymptote of the curve?",
        f"The curve climbs or falls without limit as $x$ gets close to {_num(b)}, so the vertical asymptote is "
        f"{line('x', b)}.",
        _options((line("x", b), ""), wrong), fn.figure(curve.text, win))


# Choosing between graphs, or between equations.

def _variants(curve):
    """Other functions near this one, as (text, tree) in a fixed order: one number changed, then the curve
    flipped, mirrored, moved or stretched. Each is the kind of slip a student makes."""
    f = curve.text
    out, seen = [], []

    def add(text):
        if len(text) > fn.LARGEST_TEXT:
            return
        try:
            tree = fn.read(text)
        except Bad:
            return
        if equivalent(tree, curve.tree) or any(equivalent(tree, other) for other in seen):
            return
        seen.append(tree)
        out.append((text, tree))

    for tree in _mutations(curve.tree):
        add(fn.text_of(tree))
    for text in (f"-({f})", fn.compose(f, "-x"), fn.compose(f, "x - 1"), fn.compose(f, "x + 1"), f"({f}) + 1",
                 f"({f}) - 1", f"2*({f})", fn.compose(f, "2*x"), f"({f})/2"):
        add(text)
    return out


def _distinct(chosen, tree, win):
    return all(fn.differ(tree, other, win) for other in chosen)


def match_equation(curve):
    """Which graph shows this equation? The options are graphs."""
    candidates = _variants(curve)
    win = fn.window([curve.tree], xs=fn.features(curve.tree))
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    picked = []
    for text, tree in candidates:
        if fn.shows_enough(tree, win) and fn.differ(curve.tree, tree, win) and _distinct([t for _, t in picked], tree, win):
            picked.append((text, tree))
        if len(picked) == WRONG_OPTIONS:
            break
    if len(picked) < WRONG_OPTIONS:
        raise Skip
    options = [{"text": "", "correct": True, "why": "", "figure": fn.figure(curve.text, win)}]
    for text, tree in picked:
        options.append({"text": "", "correct": False, "figure": fn.figure(text, win),
                        "why": f"This is the graph of $y = {fn.canonical(tree)}$."})
    return Question(
        f"Which graph shows $y = {fn.canonical(curve.tree)}$?",
        _check_values(curve), options)


def _check_values(curve):
    """A sentence giving two values of the function, which only the right graph passes through."""
    parts = []
    for x in (0, 1, -1, 2):
        y = fn.call(curve.tree, x)
        if fn.whole(y) and abs(y) <= fn.OFF_THE_PAGE:
            parts.append(f"when $x = {_num(x)}$, $y = {_num(round(y))}$")
        if len(parts) == 2:
            break
    if len(parts) < 2:
        return ("Compare each graph with the equation: where it crosses the axes, how high and low it goes, and "
                "its overall shape. Only one of the graphs matches all of these.")
    return f"Check points on the curve: {parts[0]} and {parts[1]}. Only one of the graphs passes through both."


def match_graph(curve):
    """Which equation does this graph show? The options are equations."""
    win = fn.window([curve.tree], xs=fn.features(curve.tree))
    if not fn.shows_enough(curve.tree, win):
        raise Skip
    picked = []
    for text, tree in _variants(curve):
        if fn.shows_enough(tree, win) and fn.differ(curve.tree, tree, win) and _distinct([t for _, t in picked], tree, win):
            picked.append((text, tree))
        if len(picked) == WRONG_OPTIONS:
            break
    if len(picked) < WRONG_OPTIONS:
        raise Skip
    key = f"$y = {fn.canonical(curve.tree)}$"
    options = [{"text": key, "correct": True, "why": ""}]
    for text, tree in picked:
        options.append({"text": f"$y = {fn.canonical(tree)}$", "correct": False, "why": _disagrees(curve, tree)})
    return Question(
        "The graph of a function is shown. Which equation does it show?",
        _check_values(curve).replace("Only one of the graphs passes through both", "Only one of the equations gives both")
        .replace("Compare each graph with the equation", "Compare each equation with the graph")
        .replace("Only one of the graphs matches", "Only one of the equations matches"), options,
        fn.figure(curve.text, win))


def _disagrees(curve, tree):
    for x in (0, 1, -1, 2, -2, 3):
        right, other = fn.call(curve.tree, x), fn.call(tree, x)
        if fn.whole(right) and fn.whole(other) and round(right) != round(other) and abs(right) <= fn.OFF_THE_PAGE:
            return (f"This equation gives $y = {_num(round(other))}$ when $x = {_num(x)}$, "
                    f"but the graph is at $y = {_num(round(right))}$ there.")
    raise Skip


# Transformations: the graph of y = f(x) is shown; which graph shows the transformed function?

def _move(name, a):
    """(LaTeX for the transformed function, how to build its text from f's text)."""
    f = r"\mathrm{f}"
    moves = {
        "right": (f"{f}(x - {a})", lambda t: fn.compose(t, f"x - {a}")),
        "left": (f"{f}(x + {a})", lambda t: fn.compose(t, f"x + {a}")),
        "up": (f"{f}(x) + {a}", lambda t: f"({t}) + {a}"),
        "down": (f"{f}(x) - {a}", lambda t: f"({t}) - {a}"),
        "stretch_y": (f"{a}{f}(x)", lambda t: f"{a}*({t})"),
        "compress_x": (f"{f}({a}x)", lambda t: fn.compose(t, f"{a}*x")),
        "stretch_x": (f"{f}\\left(\\dfrac{{x}}{{{a}}}\\right)", lambda t: fn.compose(t, f"x/{a}")),
        "reflect_x": (f"-{f}(x)", lambda t: f"-({t})"),
        "reflect_y": (f"{f}(-x)", lambda t: fn.compose(t, "-x")),
    }
    return moves[name]


FAMILIES = {
    "right": ["left", "up", "down"], "left": ["right", "up", "down"],
    "up": ["down", "right", "left"], "down": ["up", "right", "left"],
    "stretch_y": ["compress_x", "up", "stretch_x"], "compress_x": ["stretch_y", "left", "stretch_x"],
    "stretch_x": ["compress_x", "stretch_y", "right"], "reflect_x": ["reflect_y", "stretch_y", "down"],
    "reflect_y": ["reflect_x", "compress_x", "left"],
}
AMOUNTS = {"right": (1, 2, 3), "left": (1, 2, 3), "up": (1, 2, 3), "down": (1, 2, 3), "stretch_y": (2,),
           "compress_x": (2,), "stretch_x": (2,), "reflect_x": (0,), "reflect_y": (0,)}


def transformations():
    """Every (kind, amount) there is to ask about."""
    return [(kind, a) for kind, amounts in AMOUNTS.items() for a in amounts]


def transform(curve, kind, a):
    # The sibling moves use the same amount, so that only what is moved differs.
    names = [kind] + FAMILIES[kind]
    amount = {name: a if name in ("right", "left", "up", "down") else AMOUNTS[name][0] for name in names}
    graphs = []
    for name in names:
        latex_, build = _move(name, amount[name])
        text = build(curve.text)
        if len(text) > fn.LARGEST_TEXT:
            raise Skip
        graphs.append((name, latex_, text, fn.read(text)))
    trees = [curve.tree] + [t for *_, t in graphs]
    # One window for the original and every option, so that the options are comparable.
    win = fn.window(trees, xs=[-5, 5])
    if not all(fn.shows_enough(t, win) for t in trees):
        raise Skip
    if not all(fn.differ(trees[i], trees[j], win) for i in range(len(trees)) for j in range(i + 1, len(trees))):
        raise Skip
    options = []
    for index, (name, latex_, text, _) in enumerate(graphs):
        options.append({"text": "", "correct": index == 0, "figure": fn.figure(text, win),
                        "why": "" if index == 0 else f"This is the graph of $y = {latex_}$."})
    key_latex = graphs[0][1]
    return Question(
        f"The graph of $y = \\mathrm{{f}}(x)$ is shown. Which graph shows $y = {key_latex}$?",
        f"Replacing $\\mathrm{{f}}(x)$ by ${key_latex}$ moves or reshapes the whole curve in one way. "
        f"Following a few points of the original graph shows which of the options is ${key_latex}$.",
        options, fn.figure(curve.text, win))


ASKS = {"roots": roots, "y_intercept": y_intercept, "turning_point": turning_point, "asymptote": asymptote,
        "match_equation": match_equation, "match_graph": match_graph, "transform": None}
