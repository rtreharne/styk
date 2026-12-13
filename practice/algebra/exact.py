"""Exact arithmetic for polynomials and rational functions, over fractions. No floating point.

Two expressions that are rational functions are equal exactly when a/b = c/d, that is a*d = b*c,
so equivalence needs no simplification and no guessing. Everything is capped, so that no line a
student types can use much time or memory.
"""

import math
from dataclasses import dataclass
from fractions import Fraction

MAX_TERMS = 600
MAX_DEGREE = 60
MAX_POWER = 30
MAX_CANDIDATES = 20_000
MAX_FACTORED = 10**12


class NotRational(Exception):
    """The expression is not a polynomial or ratio of polynomials in its variables."""


class TooBig(Exception):
    """The working would be too large to do."""


class Unsupported(Exception):
    """Something this code deliberately does not do."""


def _monomial(pairs):
    return tuple(sorted((name, power) for name, power in pairs.items() if power))


class Poly:
    """A polynomial: {monomial: Fraction}, a monomial being a sorted tuple of (variable, power)."""

    __slots__ = ("t",)

    def __init__(self, terms=None):
        self.t = {m: c for m, c in (terms or {}).items() if c}

    @staticmethod
    def const(value):
        return Poly({(): Fraction(value)})

    @staticmethod
    def var(name):
        return Poly({((name, 1),): Fraction(1)})

    def __eq__(self, other):
        return isinstance(other, Poly) and self.t == other.t

    def __hash__(self):
        return hash(frozenset(self.t.items()))

    def __bool__(self):
        return bool(self.t)

    def add(self, other):
        out = dict(self.t)
        for m, c in other.t.items():
            out[m] = out.get(m, 0) + c
        return Poly(out)

    def neg(self):
        return Poly({m: -c for m, c in self.t.items()})

    def sub(self, other):
        return self.add(other.neg())

    def mul(self, other):
        if len(self.t) * len(other.t) > 40 * MAX_TERMS:
            raise TooBig
        out = {}
        for m1, c1 in self.t.items():
            for m2, c2 in other.t.items():
                merged = dict(m1)
                for name, power in m2:
                    merged[name] = merged.get(name, 0) + power
                m = _monomial(merged)
                out[m] = out.get(m, 0) + c1 * c2
        result = Poly(out)
        if len(result.t) > MAX_TERMS or result.degree() > MAX_DEGREE:
            raise TooBig
        return result

    def pow(self, n):
        if not 0 <= n <= MAX_POWER:
            raise TooBig
        result, base = Poly.const(1), self
        while n:
            if n & 1:
                result = result.mul(base)
            n >>= 1
            if n:
                base = base.mul(base)
        return result

    def is_constant(self):
        return all(not m for m in self.t)

    def constant(self):
        return self.t.get((), Fraction(0))

    def degree(self, name=None):
        if not self.t:
            return 0
        if name is None:
            return max(sum(p for _, p in m) for m in self.t)
        return max(dict(m).get(name, 0) for m in self.t)

    def variables(self):
        return {name for m in self.t for name, _ in m}


@dataclass(frozen=True)
class Rat:
    """A ratio of polynomials. The denominator is never zero."""

    num: Poly
    den: Poly

    @staticmethod
    def of(poly):
        return Rat(poly, Poly.const(1))

    def add(self, other):
        return Rat(self.num.mul(other.den).add(other.num.mul(self.den)), self.den.mul(other.den))

    def neg(self):
        return Rat(self.num.neg(), self.den)

    def mul(self, other):
        return Rat(self.num.mul(other.num), self.den.mul(other.den))

    def inverse(self):
        if not self.num:
            raise NotRational("division by zero")
        return Rat(self.den, self.num)

    def pow(self, n):
        base = self if n >= 0 else self.inverse()
        n = abs(n)
        return Rat(base.num.pow(n), base.den.pow(n))

    def same_as(self, other):
        return self.num.mul(other.den) == other.num.mul(self.den)

    def is_constant(self):
        return self.num.is_constant() and self.den.is_constant()


def to_rat(tree):
    """The expression as a ratio of polynomials, or NotRational if it is not one."""
    kind = tree[0]
    if kind == "n":
        return Rat.of(Poly.const(tree[1]))
    if kind == "v":
        return Rat.of(Poly.var(tree[1]))
    if kind == "neg":
        return to_rat(tree[1]).neg()
    if kind == "add":
        return to_rat(tree[1]).add(to_rat(tree[2]))
    if kind == "sub":
        return to_rat(tree[1]).add(to_rat(tree[2]).neg())
    if kind == "mul":
        return to_rat(tree[1]).mul(to_rat(tree[2]))
    if kind == "div":
        return to_rat(tree[1]).mul(to_rat(tree[2]).inverse())
    if kind == "pow":
        exponent = to_rat(tree[2])
        if not exponent.is_constant():
            raise NotRational("variable exponent")
        value = exponent.num.constant() / exponent.den.constant()
        if value.denominator != 1 or abs(value) > MAX_POWER:
            raise NotRational("exponent is not a small whole number")
        return to_rat(tree[1]).pow(int(value))
    raise NotRational("not a ratio of polynomials")


def to_poly(tree):
    """The expression as a polynomial, or NotRational if it is not exactly one."""
    rat = to_rat(tree)
    if rat.den.is_constant():
        divisor = rat.den.constant()
        return Poly({m: c / divisor for m, c in rat.num.t.items()})
    raise NotRational("not a polynomial")


# One variable: coefficient lists, lowest power first.

def coefficients(poly, name):
    """[c0, c1, ...] if the polynomial is in this one variable only, otherwise None."""
    if poly.variables() - {name}:
        return None
    out = [Fraction(0)] * (poly.degree(name) + 1)
    for m, c in poly.t.items():
        out[dict(m).get(name, 0) if m else 0] = c
    return out


def from_coefficients(coeffs, name):
    return Poly({((name, i),) if i else (): c for i, c in enumerate(coeffs) if c})


def _trim(coeffs):
    coeffs = list(coeffs)
    while coeffs and coeffs[-1] == 0:
        coeffs.pop()
    return coeffs


def divide(top, bottom):
    """(quotient, remainder) of coefficient lists."""
    top, bottom = _trim(top), _trim(bottom)
    if not bottom:
        raise ZeroDivisionError
    quotient = [Fraction(0)] * max(len(top) - len(bottom) + 1, 0)
    remainder = list(top)
    while len(remainder) >= len(bottom):
        shift = len(remainder) - len(bottom)
        factor = remainder[-1] / bottom[-1]
        quotient[shift] = factor
        for i, c in enumerate(bottom):
            remainder[shift + i] -= factor * c
        # The leading term is now exactly zero.
        remainder = _trim(remainder[:-1])
    return _trim(quotient), remainder


def gcd(a, b):
    """The monic greatest common divisor of two coefficient lists."""
    a, b = _trim(a), _trim(b)
    while b:
        a, b = b, divide(a, b)[1]
    return [c / a[-1] for c in a] if a else []


def primitive(coeffs):
    """(content, coefficients) with whole-number coefficients of no common factor and a positive lead."""
    coeffs = _trim(coeffs)
    if not coeffs:
        return Fraction(0), []
    scale = math.lcm(*(c.denominator for c in coeffs))
    whole = [int(c * scale) for c in coeffs]
    common = math.gcd(*whole)
    sign = -1 if whole[-1] < 0 else 1
    return Fraction(sign * common, scale), [Fraction(sign * w // common) for w in whole]


def _divisors(n):
    n = abs(n)
    if n > MAX_FACTORED:
        raise TooBig
    found, d = set(), 1
    while d * d <= n:
        if n % d == 0:
            found |= {d, n // d}
        d += 1
    return sorted(found)


def _value(coeffs, x):
    total = Fraction(0)
    for c in reversed(coeffs):
        total = total * x + c
    return total


def _rational_root(coeffs):
    """One rational root of a polynomial with whole-number coefficients, or None."""
    if coeffs[0] == 0:
        return Fraction(0)
    tops, bottoms = _divisors(int(coeffs[0])), _divisors(int(coeffs[-1]))
    if len(tops) * len(bottoms) * 2 > MAX_CANDIDATES:
        raise TooBig
    for p in tops:
        for q in bottoms:
            for sign in (1, -1):
                x = Fraction(sign * p, q)
                if _value(coeffs, x) == 0:
                    return x
    return None


@dataclass
class Factorisation:
    content: Fraction
    # [(coefficient list, multiplicity)], each factor primitive, irreducible where `complete`.
    factors: list
    complete: bool


def factorise(coeffs):
    """Factor a one-variable polynomial over the rationals: roots first, then what is left.

    A leftover of degree 2 or 3 with no rational root is irreducible. A leftover of degree 4 or more
    might still split into quadratics, which this does not look for, so `complete` is False then.
    """
    content, rest = primitive(coeffs)
    if not rest:
        raise Unsupported("zero has no factors")
    found = {}

    def add(factor):
        key = tuple(factor)
        found[key] = found.get(key, 0) + 1

    complete = True
    while len(rest) > 1:
        root = _rational_root(rest)
        if root is None:
            break
        factor = [Fraction(-root.numerator), Fraction(root.denominator)]
        add(factor)
        rest = divide(rest, factor)[0]
        _, rest = primitive(rest)
    if len(rest) > 1:
        add(rest)
        complete = len(rest) <= 4
    return Factorisation(content, [(list(k), m) for k, m in sorted(found.items())], complete)


def is_irreducible(coeffs):
    """True or False for degrees up to 3; None where this cannot tell."""
    coeffs = _trim(coeffs)
    if len(coeffs) <= 2:
        return True
    if len(coeffs) > 4:
        return None
    _, whole = primitive(coeffs)
    return _rational_root(whole) is None


# Surds: a + b√m with m a whole number with no square factor.

@dataclass(frozen=True)
class Surd:
    a: Fraction
    b: Fraction = Fraction(0)
    m: int = 1


def _split_square(n):
    """n = k² × m with m free of squares."""
    if n > MAX_FACTORED:
        raise TooBig
    k, m, d = 1, n, 2
    while d * d <= m:
        while m % (d * d) == 0:
            m //= d * d
            k *= d
        d += 1
    return k, m


def sqrt_of(q):
    """√q for a non-negative rational q, as (coefficient, m): the value is coefficient × √m."""
    q = Fraction(q)
    if q < 0:
        raise ValueError("negative")
    if q == 0:
        return Fraction(0), 1
    k, m = _split_square(q.numerator * q.denominator)
    return Fraction(k, q.denominator), m


def quadratic_roots(a, b, c):
    """The real roots of ax² + bx + c = 0 as Surds, smaller first. Empty if there are none."""
    a, b, c = Fraction(a), Fraction(b), Fraction(c)
    if a == 0:
        raise Unsupported("not a quadratic")
    d = b * b - 4 * a * c
    if d < 0:
        return []
    k, m = sqrt_of(d)
    if m == 1:
        return sorted({Surd((-b + s * k) / (2 * a)) for s in (1, -1)}, key=lambda s: s.a)
    low, high = Surd(-b / (2 * a), -k / (2 * a), m), Surd(-b / (2 * a), k / (2 * a), m)
    return [low, high] if a > 0 else [high, low]


def surd_value(s):
    return float(s.a) + float(s.b) * math.sqrt(s.m)


def solve(poly, name):
    """The distinct real roots of poly = 0 in one variable, exactly, as Surds in increasing order.

    Raises Unsupported where a root cannot be found exactly this way.
    """
    coeffs = coefficients(poly, name)
    if coeffs is None or not _trim(coeffs):
        raise Unsupported("needs one variable and a non-zero polynomial")
    result = factorise(coeffs)
    if not result.complete:
        raise Unsupported("a factor is too hard to solve exactly")
    roots = set()
    for factor, _ in result.factors:
        if len(factor) == 2:
            roots.add(Surd(-factor[0] / factor[1]))
        elif len(factor) == 3:
            roots.update(quadratic_roots(factor[2], factor[1], factor[0]))
        else:
            raise Unsupported("a cubic or higher factor has no exact solution here")
    return sorted(roots, key=surd_value)
