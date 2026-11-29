"""Evaluate a formula by walking its syntax tree over an allowed list. Nothing is executed."""

import ast
import math
import re

from practice.numerical.units import CONSTANTS, NONE

MAX_CHARS = 300
FUNCTIONS = {name: getattr(math, name) for name in ("sin", "cos", "tan", "asin", "acos", "atan", "exp", "log10")}
FUNCTIONS["ln"] = math.log


class Bad(Exception):
    """Why a template is rejected. Our own words, apart from names the template chose."""


class Boundary(Bad):
    """A value that must be rounded down sits too close to a whole number to trust."""


def holds(rule, values):
    """Whether a constraint is met: "a > b", "a < b", or an expression that must be above zero.

    Compared as plain SI numbers, so that a limit can be written as "d > 4e-7".
    """
    plain = {name: (value, NONE) for name, (value, _) in values.items()}
    plain.update({name: (value, NONE) for name, (value, _) in CONSTANTS.items() if name not in plain})
    parts = re.split(r"(>=|<=|>|<)", rule)
    if len(parts) == 1:
        return evaluate(rule, plain)[0] > 0
    if len(parts) != 3:
        raise Bad("a constraint is not a single comparison")
    left, right = evaluate(parts[0], plain)[0], evaluate(parts[2], plain)[0]
    return {">": left > right, ">=": left >= right, "<": left < right, "<=": left <= right}[parts[1]]


def evaluate(formula, values):
    """`values` maps names to (SI number, dimension). Returns (number, dimension, names used)."""
    if len(formula) > MAX_CHARS:
        raise Bad("formula too long")
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise Bad("formula does not parse") from None
    used = set()

    def pure(quantity):
        if quantity[1] != NONE:
            raise Bad("function applied to a quantity with units")
        return quantity[0]

    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value), NONE
        if isinstance(node, ast.Name):
            if node.id in values:
                used.add(node.id)
                return values[node.id]
            if node.id in CONSTANTS:
                return CONSTANTS[node.id]
            raise Bad("formula uses an unknown name")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            number, dimension = walk(node.operand)
            return -number, dimension
        if isinstance(node, ast.BinOp):
            (a, da), (b, db) = walk(node.left), walk(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                if da != db:
                    raise Bad("adds quantities with different units")
                return (a + b if isinstance(node.op, ast.Add) else a - b), da
            if isinstance(node.op, ast.Mult):
                return a * b, tuple(x + y for x, y in zip(da, db))
            if isinstance(node.op, ast.Div):
                return a / b, tuple(x - y for x, y in zip(da, db))
            if isinstance(node.op, ast.Pow):
                if db != NONE or abs(b) > 12:
                    raise Bad("power too large or not a pure number")
                return a**b, tuple(x * b for x in da)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1 and not node.keywords:
            name, argument = node.func.id, walk(node.args[0])
            if name == "sqrt":
                return math.sqrt(argument[0]), tuple(x / 2 for x in argument[1])
            if name == "abs":
                return abs(argument[0]), argument[1]
            if name in ("floor", "ceil"):
                number = pure(argument)
                if abs(number - round(number)) < 1e-6 * max(1.0, abs(number)):
                    raise Boundary("value sits on a whole number")
                return float(getattr(math, name)(number)), NONE
            if name in FUNCTIONS:
                return float(FUNCTIONS[name](pure(argument))), NONE
        raise Bad("formula uses something that is not allowed")

    try:
        number, dimension = walk(tree.body)
        if isinstance(number, complex) or not math.isfinite(number):
            raise Bad("formula gives no finite value")
    except (ArithmeticError, ValueError, TypeError, RecursionError):
        raise Bad("formula fails for some values") from None
    return number, dimension, used
