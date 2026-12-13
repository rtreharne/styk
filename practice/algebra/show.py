"""Write answers in one canonical form, so that the form never gives the right option away.

Polynomials are written expanded in descending powers, ratios in lowest terms with the denominator
factorised, exact numbers as fractions and surds, and roots in increasing order. What code cannot
bring to a form (trigonometry, logarithms, powers of e) is written as given, tidied only.
"""

import math
from fractions import Fraction

from practice.algebra import exact
from practice.algebra.calculus import simplify
from practice.algebra.exact import NotRational, Poly, TooBig, Unsupported
from practice.algebra.expression import number, variables
from practice.algebra.latex import latex, poly_latex, poly_tree
from practice.algebra.surd import Q2, roots_tree, to_q2, to_tree


def substitute(tree, env):
    """The tree with each variable named in env (name -> Fraction) replaced by that number."""
    kind = tree[0]
    if kind == "v":
        return number(env[tree[1]]) if tree[1] in env else tree
    if kind in ("n", "c"):
        return tree
    if kind == "neg":
        return ("neg", substitute(tree[1], env))
    if kind == "fn":
        return ("fn", tree[1], substitute(tree[2], env))
    return (kind, substitute(tree[1], env), substitute(tree[2], env))


def as_written(tree):
    """LaTeX for the tree as it stands, with only the trivial identities removed (1x, x^1, 0 + x)."""
    return latex(simplify(tree))


def _scaled(coeffs, factor):
    return [c * factor for c in coeffs]


def _product_tree(content, factors, name):
    """content × each factor ^ its multiplicity, as a tree."""
    parts = [number(content)] if content != 1 else []
    for coeffs, times in factors:
        base = poly_tree(exact.from_coefficients(coeffs, name))
        parts.append(base if times == 1 else ("pow", base, number(times)))
    tree = parts[0]
    for part in parts[1:]:
        tree = ("mul", tree, part)
    return tree


def ratio_latex(rat, together=False):
    """A ratio of polynomials in lowest terms, or None if it has more than one variable.

    With `together`, a constant denominator makes one fraction, (x - 2)/5, rather than fractions in each term.
    """
    names = rat.num.variables() | rat.den.variables()
    if len(names) > 1:
        return None
    if rat.den.is_constant():
        divisor = rat.den.constant()
        scaled = Poly({m: c / divisor for m, c in rat.num.t.items()})
        whole = 1
        for c in scaled.t.values():
            whole = whole * c.denominator // math.gcd(whole, c.denominator)
        if whole == 1 or not together:
            return poly_latex(scaled)
        top = Poly({m: c * whole for m, c in scaled.t.items()})
        return rf"\frac{{{poly_latex(top)}}}{{{whole}}}"
    name = next(iter(names))
    top, bottom = exact.coefficients(rat.num, name), exact.coefficients(rat.den, name)
    if not exact._trim(top):
        return "0"
    common = exact.gcd(top, bottom)
    if len(common) > 1:
        top, bottom = exact.divide(top, common)[0], exact.divide(bottom, common)[0]
    if len(bottom) == 1:
        return poly_latex(exact.from_coefficients(_scaled(top, 1 / bottom[0]), name))
    top_content, top_primitive = exact.primitive(top)
    bottom_content, bottom_primitive = exact.primitive(bottom)
    ratio = top_content / bottom_content
    numerator = exact.from_coefficients(_scaled(top_primitive, ratio.numerator), name)
    found = exact.factorise(bottom_primitive)
    if found.complete:
        denominator = _product_tree(ratio.denominator, found.factors, name)
    else:
        denominator = poly_tree(exact.from_coefficients(_scaled(bottom_primitive, ratio.denominator), name))
    # A single negative term puts its minus sign in front of the fraction.
    if len(numerator.t) == 1 and next(iter(numerator.t.values())) < 0:
        return "-" + latex(("div", poly_tree(numerator.neg()), denominator))
    return latex(("div", poly_tree(numerator), denominator))


def value_latex(tree):
    """A variable-free expression as an exact number if it is one, else as written."""
    try:
        return latex(to_tree(to_q2(tree)))
    except (Unsupported, ZeroDivisionError, RecursionError):
        return as_written(tree)


def expression_latex(tree, together=False):
    """An expression in its canonical form where there is one."""
    if not variables(tree):
        return value_latex(tree)
    try:
        text = ratio_latex(exact.to_rat(tree), together)
    except (NotRational, TooBig, RecursionError):
        text = None
    return text if text is not None else as_written(tree)


def split_list(text):
    """Split "a, b, c" at the commas that are not inside brackets."""
    out, depth, current = [], 0, ""
    for c in text:
        depth += (c in "([{") - (c in ")]}")
        if c == "," and depth == 0:
            out.append(current)
            current = ""
        else:
            current += c
    out.append(current)
    return [part.strip() for part in out]


def roots_latex(values, name):
    """"x = a or x = b" with the values in increasing order, or "x = (p ± q√m)/d" for a conjugate pair.

    `values` are Q2 numbers, or variable-free trees. Raises Unsupported for any that are not exact.
    """
    exact_values = sorted({v if isinstance(v, Q2) else to_q2(v) for v in values}, key=Q2.value)
    if not exact_values:
        raise Unsupported("no values")
    if len(exact_values) == 2:
        pair = roots_tree(*exact_values)
        if pair is not None:
            return f"{name} = " + latex(pair)
    return r" \text{ or } ".join(f"{name} = " + latex(to_tree(v)) for v in exact_values)


def is_zero_poly(poly):
    return not poly.t


def fraction_text(q):
    return latex(number(Fraction(q)))
