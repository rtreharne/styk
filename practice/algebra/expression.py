"""Read what a student types as algebra, into a small tree. Nothing is executed.

Trees are tuples: ("n", Fraction), ("v", "x"), ("c", "pi" | "e"), ("neg", a), ("add", a, b),
("sub", a, b), ("mul", a, b), ("div", a, b), ("pow", a, b), ("fn", name, a).

Typed as on a calculator, with the usual conventions: `^` for powers, implicit multiplication
(`2x`, `3(x+1)`, `(x+1)(x-1)`), and brackets always round a function's argument. Multiplication and
division are the same strength and go left to right, so `1/2x` is `(1/2)x`: the preview shows how a
line was read, so no student is left guessing.
"""

import re
from dataclasses import dataclass, field
from fractions import Fraction

MAX_CHARS = 200
MAX_TOKENS = 160
MAX_NODES = 250
MAX_DEPTH = 24
MAX_DIGITS = 15

FUNCTIONS = ("arcsin", "arccos", "arctan", "asin", "acos", "atan", "sqrt", "sin", "cos", "tan", "abs", "exp", "ln", "log")
ALIASES = {"asin": "arcsin", "acos": "arccos", "atan": "arctan"}
TRIG = {"sin", "cos", "tan", "arcsin", "arccos", "arctan"}

_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_SUPERSCRIPTS = re.compile("[⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
_REPLACEMENTS = {"−": "-", "–": "-", "—": "-", "×": "*", "·": "*", "⋅": "*", "∙": "*", "÷": "/", "π": "pi", "√": "sqrt",
                 "[": "(", "]": ")", "{": "(", "}": ")"}
_ALLOWED = re.compile(r"[A-Za-z0-9+\-*/^().\s]*\Z")
_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|([A-Za-z]+)|([-+*/^()]))")


class ParseError(ValueError):
    """Why a line cannot be read, in words for the student."""


@dataclass
class Parsed:
    tree: tuple
    # Whether a decimal point was typed, and each number as it was written (for "to 3 significant figures").
    has_decimal: bool = False
    literals: list = field(default_factory=list)


def normalise(text):
    text = _SUPERSCRIPTS.sub(lambda m: "^(" + m[0].translate(_SUPERSCRIPT) + ")", text)
    for old, new in _REPLACEMENTS.items():
        text = text.replace(old, new)
    return text.strip()


def _tokens(text):
    if len(text) > MAX_CHARS:
        raise ParseError("That is too long. Keep it to one expression.")
    if not text:
        raise ParseError("Type your answer.")
    if not _ALLOWED.match(text):
        bad = next(c for c in text if not _ALLOWED.match(c))
        raise ParseError(f"I cannot read “{bad}”. Use numbers, letters, + − × ÷ ^ and brackets.")
    found, pos = [], 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if not match:
            if text[pos:].strip():
                raise ParseError("I cannot read that.")
            break
        pos = match.end()
        number, word, mark = match.groups()
        if number is not None:
            if len(number.replace(".", "")) > MAX_DIGITS:
                raise ParseError("That number has too many digits.")
            if number.count(".") > 1 or number == ".":
                raise ParseError("That number is not written correctly.")
            found.append(("num", number))
        elif word is not None:
            found.extend(_words(word))
        else:
            found.append(("op", mark))
        if len(found) > MAX_TOKENS:
            raise ParseError("That is too long. Keep it to one expression.")
    return found


def _words(word):
    """A run of letters is a function, a constant, or a product of single-letter variables."""
    out, i, lower = [], 0, word.lower()
    while i < len(word):
        # Function names and pi are read in any case, since a phone may capitalise the first letter.
        for name in FUNCTIONS:
            if lower.startswith(name, i):
                out.append(("fn", ALIASES.get(name, name)))
                i += len(name)
                break
        else:
            if lower.startswith("pi", i):
                out.append(("const", "pi"))
                i += 2
            elif word[i] == "e":
                out.append(("const", "e"))
                i += 1
            else:
                out.append(("var", word[i]))
                i += 1
    return out


class _Reader:
    def __init__(self, tokens):
        self.tokens, self.at, self.depth = tokens, 0, 0
        self.has_decimal, self.literals = False, []

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else (None, None)

    def take(self):
        token = self.peek()
        self.at += 1
        return token

    def accept(self, mark):
        if self.peek() == ("op", mark):
            self.at += 1
            return True
        return False

    def deeper(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ParseError("That has too many brackets inside brackets.")

    def expression(self):
        self.deeper()
        left = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            mark = self.take()[1]
            right = self.term()
            left = ("add" if mark == "+" else "sub", left, right)
        self.depth -= 1
        return left

    def term(self):
        left = self.unary()
        while True:
            kind, value = self.peek()
            if (kind, value) in (("op", "*"), ("op", "/")):
                self.take()
                right = self.unary()
                left = ("mul" if value == "*" else "div", left, right)
            elif kind == "num":
                raise ParseError("Put × before a number, or write a power with ^ (for x squared, type x^2).")
            elif kind in ("var", "const", "fn") or (kind, value) == ("op", "("):
                left = ("mul", left, self.power())
            else:
                return left

    def unary(self):
        if self.accept("-"):
            self.deeper()
            inner = ("neg", self.unary())
            self.depth -= 1
            return inner
        if self.accept("+"):
            return self.unary()
        return self.power()

    def power(self):
        base = self.atom()
        if self.accept("^"):
            self.deeper()
            exponent = self.exponent()
            self.depth -= 1
            return ("pow", base, exponent)
        return base

    def exponent(self):
        if self.accept("-"):
            return ("neg", self.exponent())
        self.accept("+")
        return self.power()

    def atom(self):
        kind, value = self.take()
        if kind == "num":
            if "." in value:
                self.has_decimal = True
            self.literals.append(value)
            return ("n", Fraction(value))
        if kind == "var":
            return ("v", value)
        if kind == "const":
            return ("c", value)
        if kind == "fn":
            return self.function(value)
        if (kind, value) == ("op", "("):
            if self.peek() == ("op", ")"):
                raise ParseError("There is nothing inside those brackets.")
            inner = self.expression()
            if not self.accept(")"):
                raise ParseError("A bracket is not closed.")
            return inner
        if kind is None:
            raise ParseError("The expression ends too soon.")
        raise ParseError("I cannot read that. Check the signs and brackets.")

    def function(self, name):
        power = None
        if name in TRIG and self.accept("^"):
            # sin^2(x) means (sin x)^2.
            if self.peek()[0] != "num":
                raise ParseError(f"Write the power of {name} as a number, such as {name}^2(x).")
            power = self.atom()
        if self.accept("("):
            if self.peek() == ("op", ")"):
                raise ParseError(f"Put something inside {name}( ).")
            self.deeper()
            argument = self.expression()
            self.depth -= 1
            if not self.accept(")"):
                raise ParseError("A bracket is not closed.")
        elif name == "sqrt" and self.peek()[0] in ("num", "var", "const"):
            argument = self.atom()
        else:
            raise ParseError(f"Put brackets round what {name} applies to, such as {name}(x).")
        call = ("fn", name, argument)
        return ("pow", call, power) if power is not None else call


def parse(text):
    """Read a line as an expression. Raises ParseError with a message for the student."""
    reader = _Reader(_tokens(normalise(text)))
    tree = reader.expression()
    if reader.peek()[0] is not None:
        raise ParseError("There is a bracket or sign I did not expect." if reader.peek() == ("op", ")")
                         else "I could not read all of that.")
    if size(tree) > MAX_NODES:
        raise ParseError("That is too long. Keep it to one expression.")
    return Parsed(tree, reader.has_decimal, reader.literals)


def parse_equation(text):
    """Read "left = right" as two expressions."""
    parts = normalise(text).split("=")
    if len(parts) != 2:
        raise ParseError("Write one equation, with a single = sign.")
    return parse(parts[0]), parse(parts[1])


# Helpers over trees.

def children(tree):
    kind = tree[0]
    if kind in ("n", "v", "c"):
        return ()
    if kind == "neg":
        return (tree[1],)
    if kind == "fn":
        return (tree[2],)
    return (tree[1], tree[2])


def walk(tree):
    stack = [tree]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(children(node))


def size(tree):
    return sum(1 for _ in walk(tree))


def variables(tree):
    return {node[1] for node in walk(tree) if node[0] == "v"}


def number(value):
    return ("n", Fraction(value))


def terms(tree):
    """The signed terms of a sum, as (sign, tree) pairs, looking through additions and subtractions."""
    kind = tree[0]
    if kind == "add":
        return terms(tree[1]) + terms(tree[2])
    if kind == "sub":
        return terms(tree[1]) + [(-s, t) for s, t in terms(tree[2])]
    if kind == "neg":
        return [(-s, t) for s, t in terms(tree[1])]
    return [(1, tree)]


def factors(tree):
    """The factors of a product, looking through multiplications and a leading minus."""
    kind = tree[0]
    if kind == "mul":
        return factors(tree[1]) + factors(tree[2])
    if kind == "neg":
        return [number(-1)] + factors(tree[1])
    return [tree]
