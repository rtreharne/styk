"""Print an expression tree or polynomial as LaTeX that `courses.maths` can show.

Only commands that converter supports are used, and a test converts everything this prints. A
polynomial is always written in descending powers, so that the key and the wrong options of a
question share one form and the form never gives the answer away.
"""

import re
from fractions import Fraction

from practice.algebra.exact import Poly
from practice.algebra.expression import number

_ATOM, _POWER, _PRODUCT, _SUM = 4, 3, 2, 1
_CALLS = {"sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "arcsin": r"\arcsin", "arccos": r"\arccos",
          "arctan": r"\arctan", "ln": r"\ln", "log": r"\log", "exp": r"\exp"}


def _fraction(q):
    sign = "-" if q < 0 else ""
    q = abs(q)
    return f"{sign}{q.numerator}" if q.denominator == 1 else rf"{sign}\frac{{{q.numerator}}}{{{q.denominator}}}"


def _paren(text):
    return rf"\left({text}\right)"


def _show(tree):
    """(LaTeX, strength): how tightly it binds, so that brackets go only where they are needed."""
    kind = tree[0]
    if kind == "n":
        q = tree[1]
        if q < 0:
            return _fraction(q), _SUM
        return _fraction(q), (_ATOM if q.denominator == 1 else _PRODUCT)
    if kind == "v":
        return tree[1], _ATOM
    if kind == "c":
        return (r"\pi" if tree[1] == "pi" else "e"), _ATOM
    if kind == "neg":
        text, strength = _show(tree[1])
        return "-" + (_paren(text) if strength < _PRODUCT else text), _SUM
    if kind == "add":
        right = tree[2]
        if right[0] == "neg" or (right[0] == "n" and right[1] < 0):
            return _show(("sub", tree[1], right[1] if right[0] == "neg" else number(-right[1])))
        return _shown(tree[1], _SUM) + " + " + _shown(right, _SUM), _SUM
    if kind == "sub":
        return _shown(tree[1], _SUM) + " - " + _shown(tree[2], _PRODUCT), _SUM
    if kind == "pm":
        # Only for printing a pair of conjugate roots: a ± b. Not a tree anything else may read.
        return _shown(tree[1], _SUM) + r" \pm " + _shown(tree[2], _PRODUCT), _SUM
    if kind == "pm0":
        return r"\pm " + _shown(tree[1], _PRODUCT), _SUM
    if kind == "mul":
        return _product(tree[1], tree[2]), _PRODUCT
    if kind == "div":
        return rf"\frac{{{_shown(tree[1], 0)}}}{{{_shown(tree[2], 0)}}}", _ATOM
    if kind == "pow":
        return _power(tree[1], tree[2]), _POWER
    if kind == "fn":
        name, argument = tree[1], tree[2]
        inner = _shown(argument, 0)
        if name == "sqrt":
            return rf"\sqrt{{{inner}}}", _ATOM
        if name == "abs":
            return rf"\left|{inner}\right|", _ATOM
        if name == "exp":
            return f"e^{{{inner}}}", _POWER
        return rf"{_CALLS[name]}{_paren(inner)}", _ATOM
    raise ValueError("not an expression")


def _shown(tree, at_least):
    text, strength = _show(tree)
    return _paren(text) if strength < at_least else text


def _product(a, b):
    left, right = _shown(a, _PRODUCT), _shown(b, _PRODUCT)
    # A number straight after another would read as one number, and "2 \frac{1}{2}" as a mixed number.
    if right[0].isdigit() or (right.startswith(r"\frac") and left[-1].isdigit()):
        return left + r" \times " + right
    # A letter straight after a command would join its name: \pi x, not \pix.
    if right[0].isalpha() and re.search(r"\\[A-Za-z]+$", left):
        return left + " " + right
    return left + right


def _power(base, exponent):
    if base[0] == "fn" and base[1] in _CALLS and base[1] != "exp" and exponent[0] == "n" and exponent[1].denominator == 1 and exponent[1] > 0:
        # sin^2(x), not (sin(x))^2.
        text = _show(base)[0]
        return text.replace(_CALLS[base[1]], _CALLS[base[1]] + "^{" + str(exponent[1]) + "}", 1)
    inner = _paren(_show(base)[0]) if base[0] == "div" else _shown(base, _ATOM)
    return inner + "^{" + _shown(exponent, 0) + "}"


def latex(tree):
    """An expression tree as LaTeX, without dollar signs."""
    return _show(tree)[0]


def poly_tree(poly):
    """A polynomial as a tree in descending powers: highest total degree first, then by variable name."""
    if not poly.t:
        return number(0)

    def order(item):
        monomial, _ = item
        return (-sum(p for _, p in monomial), [(name, -p) for name, p in monomial])

    tree = None
    for monomial, c in sorted(poly.t.items(), key=order):
        body = None
        for name, power in monomial:
            factor = ("v", name) if power == 1 else ("pow", ("v", name), number(power))
            body = factor if body is None else ("mul", body, factor)
        if body is None:
            part = number(abs(c))
        else:
            part = body if abs(c) == 1 else ("mul", number(abs(c)), body)
        if tree is None:
            tree = ("neg", part) if c < 0 else part
        else:
            tree = ("sub" if c < 0 else "add", tree, part)
    return tree


def poly_latex(poly):
    return latex(poly_tree(poly))


def number_latex(q):
    return _fraction(Fraction(q))
