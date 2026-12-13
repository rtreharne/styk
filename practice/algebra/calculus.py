"""Differentiate and integrate expression trees, and tidy what comes out.

Differentiation covers what A level asks: sums, products, quotients, powers (of x, of a constant,
and of one function by another), the chain rule, and sin, cos, tan, inverse trigonometry, exp, ln,
log and square roots. Integration is by term for polynomials only; any other antiderivative a
template offers is *verified* by differentiating it, never trusted.
"""

from fractions import Fraction

from practice.algebra import exact
from practice.algebra.evaluate import equivalent
from practice.algebra.expression import number, variables

ZERO, ONE = number(0), number(1)


class CannotDifferentiate(Exception):
    pass


def _depends(tree, name):
    return name in variables(tree)


def _neg(a):
    return ("neg", a)


def diff(tree, name):
    """d/d(name) of the tree, as a tree that is correct but not yet tidy."""
    kind = tree[0]
    if kind in ("n", "c"):
        return ZERO
    if kind == "v":
        return ONE if tree[1] == name else ZERO
    if not _depends(tree, name):
        return ZERO
    if kind == "neg":
        return _neg(diff(tree[1], name))
    if kind in ("add", "sub"):
        return (kind, diff(tree[1], name), diff(tree[2], name))
    if kind == "mul":
        a, b = tree[1], tree[2]
        return ("add", ("mul", diff(a, name), b), ("mul", a, diff(b, name)))
    if kind == "div":
        a, b = tree[1], tree[2]
        top = ("sub", ("mul", diff(a, name), b), ("mul", a, diff(b, name)))
        return ("div", top, ("pow", b, number(2)))
    if kind == "pow":
        return _power(tree[1], tree[2], name)
    if kind == "fn":
        return _function(tree[1], tree[2], name)
    raise CannotDifferentiate


def _power(base, exponent, name):
    if not _depends(exponent, name):
        # n f^(n-1) f'
        return ("mul", ("mul", exponent, ("pow", base, ("sub", exponent, ONE))), diff(base, name))
    if not _depends(base, name):
        # a^g ln(a) g'
        return ("mul", ("mul", ("pow", base, exponent), ("fn", "ln", base)), diff(exponent, name))
    # f^g (g' ln f + g f'/f)
    return ("mul", ("pow", base, exponent),
            ("add", ("mul", diff(exponent, name), ("fn", "ln", base)), ("div", ("mul", exponent, diff(base, name)), base)))


def _function(fn, u, name):
    inner = diff(u, name)
    if fn == "sin":
        outer = ("fn", "cos", u)
    elif fn == "cos":
        outer = _neg(("fn", "sin", u))
    elif fn == "tan":
        outer = ("div", ONE, ("pow", ("fn", "cos", u), number(2)))
    elif fn == "exp":
        outer = ("fn", "exp", u)
    elif fn == "ln":
        outer = ("div", ONE, u)
    elif fn == "log":
        outer = ("div", ONE, ("mul", u, ("fn", "ln", number(10))))
    elif fn == "sqrt":
        outer = ("div", ONE, ("mul", number(2), ("fn", "sqrt", u)))
    elif fn == "arcsin":
        outer = ("div", ONE, ("fn", "sqrt", ("sub", ONE, ("pow", u, number(2)))))
    elif fn == "arccos":
        outer = _neg(("div", ONE, ("fn", "sqrt", ("sub", ONE, ("pow", u, number(2))))))
    elif fn == "arctan":
        outer = ("div", ONE, ("add", ONE, ("pow", u, number(2))))
    else:
        raise CannotDifferentiate
    return ("mul", outer, inner)


# Tidying: constants folded and the obvious identities removed. Never changes the value.

_KNOWN = {("ln", ("c", "e")): ONE, ("ln", ONE): ZERO, ("sin", ZERO): ZERO, ("cos", ZERO): ONE, ("exp", ZERO): ONE,
          ("tan", ZERO): ZERO}

def _is(tree, value):
    return tree[0] == "n" and tree[1] == value


def _step(tree):
    kind = tree[0]
    if kind in ("n", "v", "c"):
        return tree
    if kind == "neg":
        a = _step(tree[1])
        if a[0] == "n":
            return number(-a[1])
        return a[1] if a[0] == "neg" else _neg(a)
    if kind == "fn":
        a = _step(tree[2])
        if tree[1] == "sqrt" and a[0] == "n" and a[1] >= 0:
            root = _exact_root(a[1])
            if root is not None:
                return number(root)
        if (tree[1], a) in _KNOWN:
            return _KNOWN[(tree[1], a)]
        return ("fn", tree[1], a)
    a, b = _step(tree[1]), _step(tree[2])
    if kind == "add":
        if _is(a, 0):
            return b
        if _is(b, 0):
            return a
        if a[0] == "n" and b[0] == "n":
            return number(a[1] + b[1])
        if b[0] == "neg":
            return ("sub", a, b[1])
        return ("add", a, b)
    if kind == "sub":
        if _is(b, 0):
            return a
        if _is(a, 0):
            return _neg(b)
        if a[0] == "n" and b[0] == "n":
            return number(a[1] - b[1])
        if b[0] == "neg":
            return ("add", a, b[1])
        return ("sub", a, b)
    if kind == "mul":
        if _is(a, 0) or _is(b, 0):
            return ZERO
        if _is(a, 1):
            return b
        if _is(b, 1):
            return a
        if a[0] == "neg":
            return _neg(_step(("mul", a[1], b)))
        if b[0] == "neg":
            return _neg(_step(("mul", a, b[1])))
        if a[0] == "n" and b[0] == "n":
            return number(a[1] * b[1])
        # A negative number in front is a minus sign in front: -3x, not (-3)x.
        if a[0] == "n" and a[1] < 0:
            return _neg(_step(("mul", number(-a[1]), b)))
        # One fraction rather than a product with one: (1/u) v = v/u.
        if a[0] == "div":
            return _step(("div", ("mul", a[1], b), a[2]))
        if b[0] == "div":
            return _step(("div", ("mul", a, b[1]), b[2]))
        # Bring a number to the front, and merge numbers: 2 (3 x) = 6 x, x 3 = 3 x.
        if b[0] == "n" and a[0] != "n":
            return _step(("mul", b, a))
        if a[0] == "n" and b[0] == "mul" and b[1][0] == "n":
            return ("mul", number(a[1] * b[1][1]), b[2])
        if a[0] == "mul" and a[1][0] == "n" and b[0] == "n":
            return ("mul", number(a[1][1] * b[1]), a[2])
        return ("mul", a, b)
    if kind == "div":
        if _is(b, 1):
            return a
        if _is(a, 0) and not _is(b, 0):
            return ZERO
        if a[0] == "n" and b[0] == "n" and b[1] != 0:
            return number(a[1] / b[1])
        if a == b and not _is(a, 0):
            return ONE
        if a[0] == "neg":
            return _neg(_step(("div", a[1], b)))
        if b[0] == "neg":
            return _neg(_step(("div", a, b[1])))
        return ("div", a, b)
    if kind == "pow":
        if _is(b, 1):
            return a
        if _is(b, 0):
            return ONE
        if _is(a, 1):
            return ONE
        if a[0] == "n" and b[0] == "n" and b[1].denominator == 1 and abs(b[1]) <= 12 and (a[1] != 0 or b[1] > 0):
            return number(a[1] ** int(b[1]))
        return ("pow", a, b)
    return tree


def _exact_root(q):
    """√q as a Fraction if it is one."""
    k, m = exact.sqrt_of(q)
    return k if m == 1 else None


def simplify(tree):
    for _ in range(8):
        tidier = _step(tree)
        if tidier == tree:
            break
        tree = tidier
    return tree


def derivative(tree, name):
    return simplify(diff(tree, name))


# Integration of polynomials, and checking an antiderivative someone else gives.

def integrate_poly(poly, name):
    """The antiderivative of a polynomial in one variable, without the constant."""
    out = {}
    for m, c in poly.t.items():
        power = dict(m).get(name, 0)
        if set(dict(m)) - {name}:
            raise exact.Unsupported("one variable only")
        out[((name, power + 1),)] = c / (power + 1)
    return exact.Poly(out)


def is_antiderivative(candidate, integrand, name):
    """Whether differentiating the candidate gives the integrand."""
    try:
        return equivalent(diff(candidate, name), integrand)
    except (CannotDifferentiate, RecursionError):
        return False
