"""Exact numbers of the form a + b√m, with a and b fractions and m a whole number with no square factor.

Enough for the answers A level asks for: fractions, surds, and the roots of quadratics. Anything that
would need two different square roots is refused rather than approximated.
"""

import math
from dataclasses import dataclass
from fractions import Fraction

from practice.algebra import exact
from practice.algebra.exact import Unsupported, sqrt_of

MOST_POWER = 12


@dataclass(frozen=True)
class Q2:
    a: Fraction
    b: Fraction = Fraction(0)
    m: int = 1

    def __post_init__(self):
        # Whole numbers are accepted, but never kept as such: dividing them would give floats.
        object.__setattr__(self, "a", Fraction(self.a))
        object.__setattr__(self, "b", Fraction(self.b))
        if self.b == 0 and self.m != 1:
            object.__setattr__(self, "m", 1)

    def is_rational(self):
        return self.b == 0

    def __neg__(self):
        return Q2(-self.a, -self.b, self.m)

    def _joined(self, other):
        if self.b and other.b and self.m != other.m:
            raise Unsupported("two different square roots")
        return self.m if self.b else other.m

    def __add__(self, other):
        return Q2(self.a + other.a, self.b + other.b, self._joined(other))

    def __sub__(self, other):
        return self + (-other)

    def __mul__(self, other):
        m = self._joined(other)
        return Q2(self.a * other.a + self.b * other.b * m, self.a * other.b + self.b * other.a, m)

    def inverse(self):
        norm = self.a * self.a - self.b * self.b * self.m
        if norm == 0:
            raise ZeroDivisionError
        return Q2(self.a / norm, -self.b / norm, self.m)

    def __truediv__(self, other):
        return self * other.inverse()

    def __pow__(self, n):
        if abs(n) > MOST_POWER:
            raise Unsupported("power too large")
        base = self if n >= 0 else self.inverse()
        out = Q2(Fraction(1))
        for _ in range(abs(n)):
            out = out * base
        return out

    def value(self):
        return float(self.a) + float(self.b) * math.sqrt(self.m)

    def sign(self):
        """-1, 0 or 1, exactly."""
        if not self.b:
            return (self.a > 0) - (self.a < 0)
        # a + b√m: compare a² with b²m once the signs are known.
        if self.a >= 0 and self.b > 0:
            return 1
        if self.a <= 0 and self.b < 0:
            return -1
        bigger = self.b * self.b * self.m > self.a * self.a
        return (1 if self.b > 0 else -1) if bigger else (1 if self.a > 0 else -1)


def _whole_root(n, k):
    """The k-th root of a positive whole number if it is a whole number, else None."""
    guess = round(n ** (1 / k))
    for candidate in (guess - 1, guess, guess + 1):
        if candidate > 0 and candidate**k == n:
            return candidate
    return None


def to_q2(tree):
    """The exact value of a variable-free expression, or Unsupported / ZeroDivisionError."""
    kind = tree[0]
    if kind == "n":
        return Q2(tree[1])
    if kind == "neg":
        return -to_q2(tree[1])
    if kind == "add":
        return to_q2(tree[1]) + to_q2(tree[2])
    if kind == "sub":
        return to_q2(tree[1]) - to_q2(tree[2])
    if kind == "mul":
        return to_q2(tree[1]) * to_q2(tree[2])
    if kind == "div":
        return to_q2(tree[1]) / to_q2(tree[2])
    if kind == "pow":
        exponent = to_q2(tree[2])
        if not exponent.is_rational():
            raise Unsupported("a power that is not a fraction")
        base = to_q2(tree[1])
        if exponent.a.denominator == 1:
            return base ** int(exponent.a)
        # A fractional power of a positive fraction, exactly, where the root comes out whole: 27^(2/3) = 9.
        if not base.is_rational() or base.a <= 0 or exponent.a.denominator > MOST_POWER:
            raise Unsupported("a fractional power that is not exact")
        top, bottom = _whole_root(base.a.numerator, exponent.a.denominator), _whole_root(base.a.denominator, exponent.a.denominator)
        if top is None or bottom is None:
            raise Unsupported("a fractional power that is not exact")
        return Q2(Fraction(top, bottom)) ** int(exponent.a.numerator)
    if kind == "fn" and tree[1] == "sqrt":
        inner = to_q2(tree[2])
        if not inner.is_rational() or inner.a < 0:
            raise Unsupported("a root of something that is not a positive fraction")
        k, m = sqrt_of(inner.a)
        return Q2(Fraction(k)) if m == 1 else Q2(Fraction(0), k, m)
    raise Unsupported("not an exact number")


def to_tree(x):
    """A tree for x, written as one fraction over a whole-number denominator: (p + q√m) / d."""
    if x.is_rational():
        return ("n", x.a)
    d = math.lcm(x.a.denominator, x.b.denominator)
    p, q = int(x.a * d), int(x.b * d)
    root = ("fn", "sqrt", ("n", Fraction(x.m)))
    term = root if abs(q) == 1 else ("mul", ("n", Fraction(abs(q))), root)
    if p == 0:
        top = term if q > 0 else ("neg", term)
    else:
        top = ("add" if q > 0 else "sub", ("n", Fraction(p)), term)
    return top if d == 1 else ("div", top, ("n", Fraction(d)))


def roots_tree(low, high):
    """(p ± q√m) / d for a pair of conjugate roots, or None if they are not a conjugate pair."""
    if low.is_rational() or high.is_rational() or low.a != high.a or low.b != -high.b or low.m != high.m:
        return None
    x = high if high.b > 0 else low
    d = math.lcm(x.a.denominator, x.b.denominator)
    p, q = int(x.a * d), int(x.b * d)
    root = ("fn", "sqrt", ("n", Fraction(x.m)))
    term = root if q == 1 else ("mul", ("n", Fraction(q)), root)
    top = ("pm", ("n", Fraction(p)), term) if p else ("pm0", term)
    return top if d == 1 else ("div", top, ("n", Fraction(d)))


def exact_roots(poly, name):
    """The distinct real roots of a one-variable polynomial as Q2 values, increasing."""
    return [Q2(r.a, r.b, r.m) for r in exact.solve(poly, name)]
