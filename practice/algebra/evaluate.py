"""Whether two expressions are the same function.

Ratios of polynomials are compared exactly (a/b = c/d when a*d = b*c). Anything else (roots,
trigonometry, logarithms, powers of e) is compared at many points inside both domains, and the
two must be defined at exactly the same points, so that 2 ln(x) is not taken for ln(x²).
"""

import math
import random
import zlib

from practice.algebra import exact
from practice.algebra.expression import variables

POINTS_TRIED = 80
POINTS_NEEDED = 12
TOLERANCE = 1e-9
LARGEST = 1e100
RANGES = ((0.2, 3.0), (-3.0, 3.0), (1.0, 12.0), (-12.0, -1.0))


class Undefined(Exception):
    """The expression has no real value at this point."""


def value(tree, env):
    """The number the expression comes to, with each variable at the value `env` gives it."""
    try:
        return _value(tree, env)
    except (RecursionError, OverflowError, ZeroDivisionError, ValueError):
        raise Undefined from None


def _checked(x):
    if isinstance(x, complex) or not math.isfinite(x) or abs(x) > LARGEST:
        raise Undefined
    return float(x)


def _value(tree, env):
    kind = tree[0]
    if kind == "n":
        return float(tree[1])
    if kind == "v":
        if tree[1] not in env:
            raise Undefined
        return env[tree[1]]
    if kind == "c":
        return math.pi if tree[1] == "pi" else math.e
    if kind == "neg":
        return -_value(tree[1], env)
    if kind == "fn":
        return _function(tree[1], _value(tree[2], env))
    a, b = _value(tree[1], env), _value(tree[2], env)
    if kind == "add":
        return _checked(a + b)
    if kind == "sub":
        return _checked(a - b)
    if kind == "mul":
        return _checked(a * b)
    if kind == "div":
        if b == 0:
            raise Undefined
        return _checked(a / b)
    if kind == "pow":
        if (a == 0 and b <= 0) or (a < 0 and b != int(b)) or abs(b) > 400:
            raise Undefined
        return _checked(a**b)
    raise Undefined


def _function(name, x):
    if name == "sqrt":
        if x < 0:
            raise Undefined
        return math.sqrt(x)
    if name == "abs":
        return abs(x)
    if name == "ln" or name == "log":
        if x <= 0:
            raise Undefined
        return math.log(x) if name == "ln" else math.log10(x)
    if name == "exp":
        return _checked(math.exp(x))
    if name in ("arcsin", "arccos"):
        if abs(x) > 1:
            raise Undefined
        return math.asin(x) if name == "arcsin" else math.acos(x)
    if name == "arctan":
        return math.atan(x)
    if name == "tan":
        # Close to a pole the value means nothing.
        if abs(math.cos(x)) < 1e-6:
            raise Undefined
        return _checked(math.tan(x))
    if name in ("sin", "cos"):
        return math.sin(x) if name == "sin" else math.cos(x)
    raise Undefined


def close(x, y, tolerance=TOLERANCE):
    return abs(x - y) <= tolerance * max(1.0, abs(x), abs(y))


def number_of(tree):
    """The value of an expression with no variables, or None if it has none."""
    try:
        return value(tree, {})
    except Undefined:
        return None


def exactly(a, b):
    """True or False if both are ratios of polynomials, otherwise None."""
    try:
        return exact.to_rat(a).same_as(exact.to_rat(b))
    except (exact.NotRational, exact.TooBig):
        return None


def _seed(a, b):
    return zlib.crc32(repr((a, b)).encode())


def numerically(a, b):
    """Compare at many points. False if the two are ever defined differently or ever differ."""
    names = sorted(variables(a) | variables(b))
    rng = random.Random(_seed(a, b))
    agreed = 0
    for _ in range(POINTS_TRIED if names else 1):
        low, high = rng.choice(RANGES)
        env = {name: rng.uniform(low, high) for name in names}
        results = []
        for tree in (a, b):
            try:
                results.append(value(tree, env))
            except Undefined:
                results.append(None)
        if (results[0] is None) != (results[1] is None):
            return False
        if results[0] is None:
            continue
        if not close(*results):
            return False
        agreed += 1
        if agreed >= POINTS_NEEDED:
            return True
    return agreed >= (POINTS_NEEDED if names else 1)


def equivalent(a, b):
    """Whether two expression trees are the same function, where both are defined."""
    known = exactly(a, b)
    return known if known is not None else numerically(a, b)
