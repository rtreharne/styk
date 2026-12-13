"""A function of x, read from typed text and worked out exactly where it can be.

Everything the graph questions need to know about a curve (its crossings, turning point, asymptotes,
a window to draw it in, whether two curves look different) is worked out here, from the same text
the figure is drawn from. Nothing is executed from text: it goes through `practice.algebra`'s parser.
"""

import math
import re
from fractions import Fraction

from practice.algebra import calculus, exact, show
from practice.algebra.evaluate import Undefined, value
from practice.algebra.exact import NotRational, TooBig, Unsupported
from practice.algebra.expression import ParseError, parse, variables
from practice.algebra.latex import latex, poly_latex, poly_tree
from practice.numerical.formula import Bad

X = "x"
LARGEST_TEXT = 180
# A curve's values beyond this are not used to choose the window: it is off the page.
OFF_THE_PAGE = 9
MOST_WIDE, MOST_HIGH = 12, 12
SAMPLES = 41


class Skip(Exception):
    """These numbers make no good question. Not the template's fault."""


def read(text):
    try:
        tree = parse(text).tree
    except ParseError:
        raise Bad("an expression cannot be read") from None
    if variables(tree) - {X}:
        raise Bad("an expression uses a letter that is not x")
    return tree


def _number_text(q):
    q = Fraction(q)
    if q.denominator == 1:
        return str(q.numerator) if q >= 0 else f"(-{-q.numerator})"
    return f"({q.numerator}/{q.denominator})"


def text_of(tree):
    """The tree in typed form, with every operation bracketed, so that it reads back as the same tree."""
    kind = tree[0]
    if kind == "n":
        return _number_text(tree[1])
    if kind in ("v", "c"):
        return tree[1]
    if kind == "neg":
        return f"(-{text_of(tree[1])})"
    if kind == "fn":
        return f"{tree[1]}({text_of(tree[2])})"
    sign = {"add": "+", "sub": "-", "mul": "*", "div": "/", "pow": "^"}[kind]
    return f"({text_of(tree[1])}{sign}{text_of(tree[2])})"


def fill(text, env):
    """The text with each parameter (a single letter, never x) replaced by its number."""
    return re.sub(r"\b[a-wyz]\b", lambda m: _number_text(env[m[0]]) if m[0] in env else m[0], text)


def compose(text, replacement):
    """The function with x replaced by an expression: f(x - 2) from f(x) and "x - 2"."""
    return re.sub(rf"\b{X}\b", lambda m: f"({replacement})", text)


def call(tree, x):
    try:
        return value(tree, {X: float(x)})
    except Undefined:
        return None


# Exactly, where the function is a ratio of polynomials.

def ratio(tree):
    try:
        return exact.to_rat(tree)
    except (NotRational, TooBig):
        raise Skip from None


def _coefficients(poly):
    found = exact.coefficients(poly, X)
    if found is None:
        raise Skip
    return found


def at(rat, x):
    """The exact value at x, or None where the denominator is zero."""
    bottom = exact._value(_coefficients(rat.den), Fraction(x))
    return None if bottom == 0 else exact._value(_coefficients(rat.num), Fraction(x)) / bottom


def whole_roots(poly):
    """The distinct real roots of a polynomial, if every one is a whole number; else Skip."""
    if not poly.t:
        raise Skip
    try:
        found = exact.solve(poly, X)
    except Unsupported:
        raise Skip from None
    if any(r.b != 0 or r.a.denominator != 1 for r in found):
        raise Skip
    return [int(r.a) for r in found]


def zeros(rat):
    """Where the curve meets the x axis, all whole numbers."""
    bottom = set(whole_roots(rat.den)) if rat.den.degree(X) else set()
    return [r for r in whole_roots(rat.num) if r not in bottom]


def breaks(rat):
    """Where the denominator is zero and the numerator is not: the vertical asymptotes. A hole is a Skip."""
    if not rat.den.degree(X):
        return []
    top = set(whole_roots(rat.num)) if rat.num.t and rat.num.degree(X) else set()
    found = whole_roots(rat.den)
    if top & set(found):
        raise Skip
    return found


def features(tree):
    """The x values worth showing (whole-number roots and asymptotes), as many as can be worked out."""
    try:
        rat = ratio(tree)
    except Skip:
        return []
    found = []
    for part in (lambda: zeros(rat), lambda: breaks(rat)):
        try:
            found += part()
        except Skip:
            pass
    return found


def stationary(tree):
    """[(x, y)] where the gradient is zero, all whole numbers; else Skip."""
    rat = ratio(tree)
    try:
        slope = exact.to_poly(calculus.derivative(tree, X))
    except (calculus.CannotDifferentiate, NotRational, TooBig):
        raise Skip from None
    points = []
    for x in whole_roots(slope):
        y = at(rat, x)
        if y is None or y.denominator != 1:
            raise Skip
        points.append((x, int(y)))
    return points


def whole(value_):
    return value_ is not None and abs(value_ - round(value_)) < 1e-9


# Printing, in one form, so that the form never gives the answer away.

def canonical(tree):
    """LaTeX for the function in one form: a polynomial in descending powers, a ratio over one denominator."""
    try:
        return poly_latex(exact.to_poly(tree))
    except (NotRational, TooBig):
        pass
    try:
        return show.ratio_latex(exact.to_rat(tree))
    except (NotRational, TooBig):
        return latex(calculus.simplify(tree))


# A window to draw in, and whether curves differ in it.

def window(trees, xs=(), ys=()):
    """((x0, x1), (y0, y1)) in whole numbers, wide enough for what matters and no wider; else Skip."""
    points = sorted({Fraction(x) for x in xs} | {Fraction(0)})
    x0, x1 = math.floor(points[0]) - 1, math.ceil(points[-1]) + 1
    while x1 - x0 < 6:
        x0, x1 = x0 - 1, x1 + 1
    if x1 - x0 > MOST_WIDE:
        raise Skip
    seen = [float(y) for y in ys] + [0.0]
    for tree in trees:
        for i in range(x0, x1 + 1):
            y = call(tree, i)
            if y is not None and abs(y) <= OFF_THE_PAGE:
                seen.append(y)
    if len(seen) < 6:
        raise Skip
    y0, y1 = math.floor(min(seen)) - 1, math.ceil(max(seen)) + 1
    while y1 - y0 < 4:
        y0, y1 = y0 - 1, y1 + 1
    if y1 - y0 > MOST_HIGH:
        # Too tall to show whole: keep what matters in view and let the curve leave the top or bottom.
        low, high = math.floor(min([float(y) for y in ys] + [0])), math.ceil(max([float(y) for y in ys] + [0]))
        if high - low > MOST_HIGH - 2:
            raise Skip
        y0 = low - (MOST_HIGH - (high - low)) // 2
        y1 = y0 + MOST_HIGH
    return (x0, x1), (y0, y1)


def _sampled(tree, win):
    (x0, x1), _ = win
    return [call(tree, x0 + (x1 - x0) * i / (SAMPLES - 1)) for i in range(SAMPLES)]


def shows_enough(tree, win):
    """Whether much of the curve is in view."""
    _, (y0, y1) = win
    inside = [y for y in _sampled(tree, win) if y is not None and y0 <= y <= y1]
    return len(inside) >= SAMPLES * 0.3


def differ(a, b, win):
    """Whether two curves look different in this window: they part by a clear margin in several places."""
    _, (y0, y1) = win
    span = y1 - y0
    apart = 0
    for ya, yb in zip(_sampled(a, win), _sampled(b, win)):
        if (ya is None) != (yb is None):
            apart += 1
        elif ya is not None and abs(ya - yb) >= 0.1 * span:
            apart += 1
    return apart >= 5


def figure(text, win):
    """The figure description for one curve in a window."""
    (x0, x1), (y0, y1) = win
    return {"x": {"min": x0, "max": x1, "label": "x"}, "y": {"min": y0, "max": y1, "label": "y"},
            "curves": [{"expr": text}]}
