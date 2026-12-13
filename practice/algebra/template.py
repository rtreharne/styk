"""Algebra templates: a question whose numbers code chooses and whose answer code computes.

The model writes expressions with parameters; code draws the parameters, works out the answer by
the relation the template names (expand, differentiate, solve...), and rejects the template if the
model's own answer disagrees. Wrong options are the model's likely mistakes, kept only if they are
really different from the answer, with code-made near misses to fill the gaps. Every option is written
in one canonical form (`show.py`), so that the form never gives the right one away.

Everything here is code: nothing is executed from text, and no model is called.
"""

import itertools
import random
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Callable

from courses.templatetags.richtext import maths_problem
from drafting.science import plain_maths
from practice import checks
from practice.algebra import calculus, exact, show
from practice.algebra.evaluate import close, equivalent, number_of, value
from practice.algebra.exact import NotRational, TooBig, Unsupported
from practice.algebra.expression import ParseError, number, parse, parse_equation, variables, walk
from practice.algebra.latex import latex, poly_latex, poly_tree
from practice.algebra.surd import Q2, to_q2, to_tree
from practice.numerical import formula
from practice.numerical.template import MATHS, _ASKS, _UNSEEN, check_text

RELATIONS = ("expand", "factorise", "simplify", "derivative", "derivative_at", "integral", "definite_integral",
             "roots", "coefficient", "evaluate", "equivalent")
# The slots each relation needs, besides any steps the solution wants.
REQUIRED = {
    "expand": {"given", "answer"}, "factorise": {"given", "answer"}, "simplify": {"given", "answer"},
    "derivative": {"given", "answer"}, "derivative_at": {"given", "at", "answer"}, "integral": {"given", "answer"},
    "definite_integral": {"given", "lower", "upper", "answer"}, "roots": {"given", "answer"},
    "coefficient": {"given", "power", "answer"}, "evaluate": {"given", "answer"}, "equivalent": {"given"},
}
VARIABLES = ("x", "y", "t")
PARAMETER_NAMES = set("abcdfghjkmnpqrsuvw")
MOST_PARAMETERS, MOST_SPREAD = 4, 60
MOST_COMBINATIONS = 600
FEWEST_VERSIONS = 10
SLOT = re.compile(r"\[\[([a-z][a-z0-9]+)\]\]")
# The stem already puts its own brackets round the integrand.
BRACKETED = re.compile(r"(\(|\\left\()\s*\[\[given\]\]")
# A letter standing alone in prose is a symbol: "a" and "A" can be the article.
BARE_LETTER = re.compile(r"(?<![\w\\$])[b-zB-Z](?![\w$])")
PARAMETER_MARK = re.compile(r"\[\[([a-z])\]\]")
COMPARISON = re.compile(r"(>=|<=|!=|==|>|<)")
BIG_NUMBER = re.compile(r"\d{5,}")
MOST_COEFFICIENT = 999
MOST_TERMS = 8


# The same exception the numerical templates raise, so that shared checks need no translating.
Bad = formula.Bad


class Skip(Exception):
    """This choice of numbers makes no good question. Not the template's fault."""


@dataclass
class Built:
    """One filled-in version, worked out: the key, and what is needed to offer other answers beside it."""

    key: str
    # Whether a candidate (a list of trees) is the same answer as the key; how it is written; whether two are the same.
    same: Callable
    show: Callable
    equal: Callable
    candidates: list = field(default_factory=list)
    fillers: list = field(default_factory=list)
    extra: list = field(default_factory=list)


# Reading and checking a template.

PREFERRED_NAMES = "pqrsuvw"
_LETTER = re.compile(r"(?<![A-Za-z])[a-z](?![A-Za-z])")


def tidy_parameters(data):
    """The template with each parameter named by a letter the text will not use as a general symbol.

    The model names parameters after the notes (k, n), which the worked solution then uses for the rule.
    Renaming changes only identifiers, in expressions and in the marks that stand for the numbers.
    """
    names = [p["name"] for p in data["parameters"]]
    free = [c for c in PREFERRED_NAMES if c not in names]
    rename = {}
    for name in names:
        if name not in PREFERRED_NAMES and free:
            rename[name] = free.pop(0)
    if not rename:
        return data

    def expression(text):
        return _LETTER.sub(lambda m: rename.get(m[0], m[0]), text)

    def prose(text):
        return PARAMETER_MARK.sub(lambda m: f"[[{rename.get(m[1], m[1])}]]", text)

    return {
        **data,
        "parameters": [{**p, "name": rename.get(p["name"], p["name"])} for p in data["parameters"]],
        "constraints": [expression(c) for c in data["constraints"]],
        "slots": [{**s, "expression": expression(s["expression"])} for s in data["slots"]],
        "mistakes": [{**m, "expression": expression(m["expression"]), "why": prose(m["why"])} for m in data["mistakes"]],
        "equivalents": [expression(e) for e in data.get("equivalents", [])],
        "stem": prose(data["stem"]),
        "solution": prose(data["solution"]),
    }


class Template:
    def __init__(self, data):
        self.data = data
        self.relation = data["relation"]
        if self.relation not in RELATIONS:
            raise Bad("an unknown kind of question")
        self.variable = data["variable"]
        if self.variable not in VARIABLES:
            raise Bad("an unknown variable")
        self.parameters = self._parameters(data["parameters"])
        self.slots = self._slots(data["slots"])
        self.constraints = [self._constraint(c) for c in data["constraints"]]
        self.mistakes = [(m["why"], self._candidate(m["expression"], "a mistake")) for m in data["mistakes"]]
        self.equivalents = [self._tree(e, "an equivalent") for e in data.get("equivalents", [])]
        if self.relation == "equivalent" and len(self.equivalents) < 3:
            raise Bad("fewer than three equivalent expressions")
        if self.relation != "equivalent" and self.equivalents:
            raise Bad("equivalents given for a question that does not use them")
        if len(self.mistakes) < 2 and self.relation != "equivalent":
            raise Bad("fewer than two likely mistakes")
        self._wording()

    def _parameters(self, items):
        names = [p["name"] for p in items]
        if len(items) > MOST_PARAMETERS or len(set(names)) != len(names) or not set(names) <= PARAMETER_NAMES:
            raise Bad("parameters must have different single-letter names, and not many")
        for p in items:
            if not (isinstance(p["low"], int) and isinstance(p["high"], int)) or not p["low"] <= p["high"]:
                raise Bad("a parameter has an impossible range")
            if p["high"] - p["low"] > MOST_SPREAD or max(abs(p["low"]), abs(p["high"])) > 99:
                raise Bad("a parameter's range is too wide")
        return {p["name"]: (p["low"], p["high"]) for p in items}

    def _allowed(self):
        return set(self.parameters) | {self.variable}

    def _tree(self, text, what):
        try:
            tree = parse(text).tree
        except ParseError:
            raise Bad(f"{what} cannot be read") from None
        if not variables(tree) <= self._allowed():
            raise Bad(f"{what} uses a letter that is not a parameter or the variable")
        return tree

    def _candidate(self, text, what):
        """A list of trees: one, or for roots a list separated by commas."""
        if self.relation == "roots":
            return [self._tree(part, what) for part in show.split_list(text)]
        return [self._tree(text, what)]

    def _slots(self, items):
        names = [s["name"] for s in items]
        if len(set(names)) != len(names) or any(not re.fullmatch(r"[a-z][a-z0-9]+", n) for n in names):
            raise Bad("slot names must be different and plain")
        slots = {}
        for s in items:
            if s["name"] == "given" and self.relation == "roots" and "=" not in s["expression"]:
                raise Bad("the equation to solve is not written with =")
            if s["name"] == "given" and self.relation == "roots":
                try:
                    left, right = parse_equation(s["expression"])
                except ParseError:
                    raise Bad("the equation cannot be read") from None
                if not (variables(left.tree) | variables(right.tree)) <= self._allowed():
                    raise Bad("the equation uses a letter that is not a parameter or the variable")
                slots["given"] = ("equation", left.tree, right.tree)
            elif s["name"] == "answer" and self.relation == "roots":
                slots["answer"] = self._candidate(s["expression"], "the answer")
            else:
                slots[s["name"]] = self._tree(s["expression"], f"the {s['name']} expression")
        missing = REQUIRED[self.relation] - set(slots)
        if missing:
            raise Bad("a needed expression is missing: " + ", ".join(sorted(missing)))
        return slots

    def _constraint(self, text):
        parts = COMPARISON.split(text)
        if len(parts) != 3:
            raise Bad("a constraint is not a single comparison")
        return self._tree(parts[0], "a constraint"), parts[1], self._tree(parts[2], "a constraint")

    def _wording(self):
        stem, solution = self.data["stem"], self.data["solution"]
        if len(stem) > 1_500 or len(solution) > 2_500:
            raise Bad("too long")
        for text in (stem, solution):
            check_text(SLOT.sub(" ", PARAMETER_MARK.sub(" ", text)))
            for name in SLOT.findall(text):
                if name not in self.slots and not (name == "answer" and text is solution):
                    raise Bad("the text uses an expression that was not given")
        if "given" not in SLOT.findall(stem):
            raise Bad("the question does not show what it is about")
        if "answer" in SLOT.findall(stem) or (self.relation == "equivalent" and "answer" in SLOT.findall(solution)):
            raise Bad("the question gives away its answer")
        for text in (stem, solution):
            for span in MATHS.finditer(text):
                if PARAMETER_MARK.search(span[0]):
                    raise Bad("a number is written inside maths: use an expression")
        for mistake in self.data["mistakes"]:
            check_text(mistake["why"])
        self._prose([stem, solution, *(m["why"] for m in self.data["mistakes"])])
        if _UNSEEN.search(stem):
            raise Bad("refers to something the student cannot see")
        if len(_ASKS.findall(stem)) > 1:
            raise Bad("asks for more than one thing")

    def _prose(self, texts):
        """Every symbol outside the maths is written as LaTeX, and none is a bare letter or a plain-text sum."""
        names = [*self.slots, "answer"]
        for text in texts:
            try:
                filled = _fill(text, {n: "Q" for n in names}, {n: Fraction(1) for n in self.parameters})
            except KeyError:
                raise Bad("the text names a number that is not a parameter") from None
            if problem := plain_maths(filled):
                raise Bad(problem)
            if BARE_LETTER.search(MATHS.sub(" ", filled)):
                raise Bad("a symbol is not written as LaTeX")
            # A parameter's letter means nothing once its number is drawn.
            for span in MATHS.findall(filled):
                bare = re.sub(r"\\(?:mathrm|text)\{[^{}]*\}|\\[A-Za-z]+", " ", span)
                if any(letter in bare for letter in self.parameters):
                    raise Bad("the text uses a parameter's letter as a symbol")

    # Drawing numbers.

    def combinations(self, seed=1):
        names = list(self.parameters)
        spaces = [range(low, high + 1) for low, high in self.parameters.values()]
        total = 1
        for space in spaces:
            total *= len(space)
        rng = random.Random(seed)
        if total <= MOST_COMBINATIONS:
            found = list(itertools.product(*spaces))
            rng.shuffle(found)
        else:
            corners = list(itertools.product(*((s[0], s[-1]) for s in spaces)))
            found = corners + [tuple(rng.choice(s) for s in spaces) for _ in range(MOST_COMBINATIONS)]
        for combination in dict.fromkeys(found):
            yield {n: Fraction(v) for n, v in zip(names, combination)}

    def allowed(self, env):
        for left, mark, right in self.constraints:
            try:
                difference = to_q2(show.substitute(left, env)) - to_q2(show.substitute(right, env))
            except (Unsupported, ZeroDivisionError):
                return False
            sign = difference.sign()
            if not {">": sign > 0, ">=": sign >= 0, "<": sign < 0, "<=": sign <= 0, "==": sign == 0, "!=": sign != 0}[mark]:
                return False
        return True

    def sub(self, name, env):
        return show.substitute(self.slots[name], env)

    def printed(self, env):
        """Each slot as LaTeX, as it is to be shown."""
        out = {}
        for name, item in self.slots.items():
            if name == "answer":
                continue
            if item[0] == "equation":
                out[name] = show.as_written(show.substitute(item[1], env)) + " = " + show.as_written(show.substitute(item[2], env))
            else:
                tree = calculus.simplify(show.substitute(item, env))
                out[name] = latex(tree)
                if name == "given" and self.relation in ("integral", "definite_integral") and tree[0] in ("add", "sub") \
                        and r"\int" in self.data["stem"] and not BRACKETED.search(self.data["stem"]):
                    out[name] = rf"\left({out[name]}\right)"
        return out


# Making other answers.

def _mutations(tree, inside_exponent=False):
    """Copies of the tree with one number changed: its sign, or by one. Numbers in exponents are left alone."""
    kind = tree[0]
    if kind == "n" and not inside_exponent and tree[1] != 0:
        q = tree[1]
        for changed in (-q, q + 1, q - 1):
            if changed != q:
                yield number(changed)
    elif kind == "neg":
        for sub in _mutations(tree[1], inside_exponent):
            yield ("neg", sub)
    elif kind == "fn":
        for sub in _mutations(tree[2], inside_exponent):
            yield ("fn", tree[1], sub)
    elif kind in ("add", "sub", "mul", "div", "pow"):
        for sub in _mutations(tree[1], inside_exponent):
            yield (kind, sub, tree[2])
        for sub in _mutations(tree[2], inside_exponent or kind == "pow"):
            yield (kind, tree[1], sub)


def _poly_variants(poly):
    """Polynomials near this one: a term's sign changed, a term dropped, a coefficient out by one."""
    ordered = sorted(poly.t.items(), key=lambda item: -sum(p for _, p in item[0]))
    lead = ordered[0][0] if ordered else None

    def changed(monomial, coefficient):
        terms = dict(poly.t)
        if coefficient:
            terms[monomial] = Fraction(coefficient)
        else:
            del terms[monomial]
        return exact.Poly(terms)

    for monomial, c in ordered:
        if monomial != lead:
            yield changed(monomial, -c)
    if len(ordered) >= 3:
        for monomial, _ in ordered[1:]:
            yield changed(monomial, 0)
    for monomial, c in ordered:
        if monomial != lead:
            yield changed(monomial, c + 1)
            yield changed(monomial, c - 1)
    if lead is not None:
        yield changed(lead, -ordered[0][1])


def _small(poly):
    return all(abs(c.numerator) <= MOST_COEFFICIENT and c.denominator <= 99 for c in poly.t.values()) and len(poly.t) <= MOST_TERMS


def _same_tree(a, b):
    return equivalent(a[0], b[0])


def _factorised(poly, name):
    """The polynomial as a product of its factors, in a fixed order, or Unsupported."""
    coeffs = exact.coefficients(poly, name)
    if coeffs is None or not exact._trim(coeffs):
        raise Unsupported("one variable and not zero")
    found = exact.factorise(coeffs)
    if not found.complete:
        raise Unsupported("cannot be sure it is fully factorised")
    return found


def _factorised_tree(found, name):
    return calculus.simplify(show._product_tree(found.content, found.factors, name))


# Each relation: how to work out the key from the template and one choice of numbers.

def _need_work(tree):
    for node in walk(tree):
        if node[0] == "mul" and any(c[0] in ("add", "sub") for c in (node[1], node[2])):
            return True
        if node[0] == "pow" and node[1][0] in ("add", "sub"):
            return True
    return False


def _agrees(model, key, what):
    if not equivalent(model, key):
        raise Bad(f"the model's {what} disagrees with the one worked out in code")


def _build_expand(t, env):
    given = t.sub("given", env)
    if not _need_work(given):
        raise Skip
    try:
        poly = exact.to_poly(given)
    except (NotRational, TooBig):
        raise Bad("the expression to expand is not a polynomial") from None
    if poly.degree() < 2 or len(poly.t) < 2 or not _small(poly):
        raise Skip
    _agrees(t.sub("answer", env), given, "answer")
    return _poly_built(poly, t.variable)


def _poly_built(poly, name):
    key_tree = poly_tree(poly)
    fillers = [[poly_tree(v)] for v in _poly_variants(poly) if v.t and _small(v)]
    return Built(poly_latex(poly), lambda c: equivalent(c[0], key_tree), lambda c: show.expression_latex(c[0]),
                 _same_tree, fillers=fillers)


def _build_factorise(t, env):
    given = t.sub("given", env)
    try:
        poly = exact.to_poly(given)
        found = _factorised(poly, t.variable)
    except (NotRational, TooBig):
        raise Bad("the polynomial to factorise is not one") from None
    except Unsupported:
        raise Skip from None
    count = sum(times for _, times in found.factors)
    if count < 2 or not _small(poly) or found.content.denominator != 1 or abs(found.content) > 20:
        raise Skip
    # The question gives the polynomial expanded: one already written as a product is no question.
    if _need_work(calculus.simplify(given)):
        raise Skip
    key_tree = _factorised_tree(found, t.variable)
    _agrees(t.sub("answer", env), given, "answer")

    def written(candidate):
        try:
            other = exact.to_poly(candidate[0])
        except (NotRational, TooBig):
            raise Unsupported("not a polynomial") from None
        return latex(_factorised_tree(_factorised(other, t.variable), t.variable))

    fillers = []
    for index, (coeffs, times) in enumerate(found.factors):
        if len(coeffs) == 2 and coeffs[0] != 0:
            altered = list(found.factors)
            altered[index] = ([-coeffs[0], coeffs[1]], times)
            fillers.append([show._product_tree(found.content, altered, t.variable)])
    if found.content != 1:
        fillers.append([show._product_tree(1, found.factors, t.variable)])
    return Built(latex(key_tree), lambda c: equivalent(c[0], given), written, _same_tree, fillers=fillers)


def _build_simplify(t, env):
    given = t.sub("given", env)
    try:
        rat = exact.to_rat(given)
    except (NotRational, TooBig):
        raise Bad("the expression to simplify is not a ratio of polynomials") from None
    names = rat.num.variables() | rat.den.variables()
    if names != {t.variable}:
        raise Skip
    top, bottom = exact.coefficients(rat.num, t.variable), exact.coefficients(rat.den, t.variable)
    common = exact.gcd(top, bottom)
    if len(common) < 2 or not exact._trim(top) or not _small(rat.num) or not _small(rat.den):
        raise Skip
    text = show.ratio_latex(rat, together=True)
    if text is None:
        raise Skip
    _agrees(t.sub("answer", env), given, "answer")
    reduced_top, reduced_bottom = exact.divide(top, common)[0], exact.divide(bottom, common)[0]
    num_poly = exact.from_coefficients(reduced_top, t.variable)
    den_poly = exact.from_coefficients(reduced_bottom, t.variable)
    fillers = []
    for variant in _poly_variants(num_poly):
        if variant.t:
            fillers.append([("div", poly_tree(variant), poly_tree(den_poly))])
    for variant in _poly_variants(den_poly):
        if variant.t:
            fillers.append([("div", poly_tree(num_poly), poly_tree(variant))])
    return Built(text, lambda c: equivalent(c[0], given), lambda c: show.expression_latex(c[0], together=True),
                 _same_tree, fillers=fillers)


def _is_rational(tree):
    try:
        exact.to_rat(tree)
        return True
    except (NotRational, TooBig):
        return False


def _build_derivative(t, env):
    given = t.sub("given", env)
    try:
        computed = calculus.derivative(given, t.variable)
    except (calculus.CannotDifferentiate, RecursionError):
        raise Bad("the expression cannot be differentiated here") from None
    if t.variable not in variables(computed):
        raise Skip
    model = t.sub("answer", env)
    _agrees(model, computed, "derivative")
    text = show.expression_latex(computed if _is_rational(computed) else model)
    return Built(text, lambda c: equivalent(c[0], computed), lambda c: show.expression_latex(c[0]), _same_tree,
                 fillers=[[m] for m in _mutations(model)])


def _antiderivative(t, env, integrand):
    """The model's antiderivative, checked by differentiating it; for a polynomial, worked out here too."""
    model = t.sub("antiderivative", env) if "antiderivative" in t.slots else t.sub("answer", env)
    if not calculus.is_antiderivative(model, integrand, t.variable):
        raise Bad("the model's antiderivative does not differentiate back to the integrand")
    try:
        return calculus.integrate_poly(exact.to_poly(integrand), t.variable), model
    except (NotRational, TooBig, Unsupported):
        return None, model


def _build_integral(t, env):
    given = t.sub("given", env)
    poly, model = _antiderivative(t, env, given)
    if poly is not None and not _small(poly):
        raise Skip
    shown = poly_tree(poly) if poly is not None else model
    key = show.expression_latex(shown)
    return Built(key + " + c", lambda c: calculus.is_antiderivative(c[0], given, t.variable),
                 lambda c: show.expression_latex(c[0]) + " + c", _same_tree,
                 fillers=[[m] for m in _mutations(shown)],
                 extra=[{"text": key, "why": "A constant of integration, $+c$, is needed."}])


def _same_value(a, b):
    """Whether two candidates are the same number: exactly if both are exact, otherwise as decimals."""
    first, second = _exact(a[0]), _exact(b[0])
    if first is not None and second is not None:
        return first == second
    x, y = number_of(a[0]), number_of(b[0])
    return x is not None and y is not None and close(x, y, 1e-9)


def _value_built(key_q2, key_float, model, fillers):
    """For answers that are numbers. Exact where possible, otherwise compared as decimals."""
    key_tree = to_tree(key_q2) if key_q2 is not None else model

    def same(c):
        return _same_value(c, [key_tree])

    return Built(latex(key_tree) if key_q2 is not None else show.value_latex(model), same,
                 lambda c: show.value_latex(c[0]), _same_value, fillers=fillers)


def _exact(tree):
    try:
        return to_q2(tree)
    except (Unsupported, ZeroDivisionError, RecursionError):
        return None


def _number_fillers(key_q2, model):
    if key_q2 is not None:
        one, two = Q2(Fraction(1)), Q2(Fraction(2))
        candidates = [-key_q2, key_q2 + one, key_q2 - one, key_q2 * two, key_q2 + two, key_q2 - two]
        if key_q2.sign() != 0:
            candidates.append(one / key_q2)
            candidates.append(key_q2 / two)
        out = []
        for c in candidates:
            try:
                out.append([to_tree(c)])
            except Exception:
                continue
        return out
    return [[m] for m in _mutations(model)]


def _build_derivative_at(t, env):
    given, at = t.sub("given", env), t.sub("at", env)
    try:
        computed = calculus.derivative(given, t.variable)
    except (calculus.CannotDifferentiate, RecursionError):
        raise Bad("the expression cannot be differentiated here") from None
    point = _exact(at)
    if point is None or not point.is_rational():
        raise Bad("the point is not a whole number or fraction")
    here = show.substitute(computed, {t.variable: point.a})
    key_q2 = _exact(here)
    float_value = number_of(here)
    if float_value is None:
        raise Skip
    model = t.sub("answer", env)
    answer_value = number_of(model)
    if answer_value is None or not close(answer_value, float_value, 1e-9):
        raise Bad("the model's value disagrees with the one worked out in code")
    if key_q2 is not None and (abs(key_q2.a) > 9999 or abs(key_q2.b) > 9999):
        raise Skip
    return _value_built(key_q2, float_value, model, _number_fillers(key_q2, model))


def _build_definite_integral(t, env):
    given, lower, upper = t.sub("given", env), t.sub("lower", env), t.sub("upper", env)
    low, high = _exact(lower), _exact(upper)
    if low is None or high is None or not low.is_rational() or not high.is_rational() or low.a == high.a:
        raise Bad("the limits must be different whole numbers or fractions")
    model_antiderivative = t.sub("antiderivative", env) if "antiderivative" in t.slots else None
    if model_antiderivative is not None and not calculus.is_antiderivative(model_antiderivative, given, t.variable):
        raise Bad("the model's antiderivative does not differentiate back to the integrand")
    try:
        exact_poly = calculus.integrate_poly(exact.to_poly(given), t.variable)
    except (NotRational, TooBig, Unsupported):
        exact_poly = None
        if model_antiderivative is None:
            raise Bad("a definite integral of anything but a polynomial needs an antiderivative") from None
    model = t.sub("answer", env)
    if exact_poly is not None:
        key_q2 = Q2(_eval_poly(exact_poly, t.variable, high.a) - _eval_poly(exact_poly, t.variable, low.a))
        float_value = float(key_q2.a)
    else:
        top = show.substitute(model_antiderivative, {t.variable: high.a})
        bottom = show.substitute(model_antiderivative, {t.variable: low.a})
        float_value = number_of(("sub", top, bottom))
        key_q2 = None
        if float_value is None:
            raise Skip
    answer_value = number_of(model)
    if answer_value is None or not close(answer_value, float_value, 1e-9):
        raise Bad("the model's value disagrees with the one worked out in code")
    if key_q2 is not None and (key_q2.a == 0 or abs(key_q2.a.numerator) > 9999 or key_q2.a.denominator > 99):
        raise Skip
    return _value_built(key_q2, float_value, model, _number_fillers(key_q2, model))


def _eval_poly(poly, name, x):
    return sum(c * x ** dict(m).get(name, 0) for m, c in poly.t.items())


def _build_roots(t, env):
    kind = t.slots["given"]
    if kind[0] == "equation":
        left, right = show.substitute(kind[1], env), show.substitute(kind[2], env)
        both = ("sub", left, right)
    else:
        both = t.sub("given", env)
    try:
        poly = exact.to_poly(both)
    except (NotRational, TooBig):
        raise Bad("the equation is not a polynomial equation") from None
    try:
        roots = [Q2(r.a, r.b, r.m) for r in exact.solve(poly, t.variable)]
    except Unsupported:
        raise Skip from None
    if not 1 <= len(roots) <= 3 or not _small(poly):
        raise Skip
    answer = [show.substitute(a, env) for a in t.slots["answer"]]
    try:
        given_roots = {to_q2(a) for a in answer}
    except (Unsupported, ZeroDivisionError):
        raise Bad("the model's solutions are not exact numbers") from None
    if given_roots != set(roots):
        raise Bad("the model's solutions disagree with the ones worked out in code")
    key = {r for r in roots}

    def values(candidate):
        return {to_q2(c) for c in candidate}

    def same(candidate):
        try:
            return values(candidate) == key
        except (Unsupported, ZeroDivisionError):
            return False

    def equal(a, b):
        try:
            return values(a) == values(b)
        except (Unsupported, ZeroDivisionError):
            return False

    fillers = []
    negated = [-r for r in roots]
    fillers.append([to_tree(r) for r in negated])
    for index in range(len(roots)):
        if len(roots) > 1:
            fillers.append([to_tree(r) for i, r in enumerate(roots) if i != index])
        flipped = [-r if i == index else r for i, r in enumerate(roots)]
        fillers.append([to_tree(r) for r in flipped])
    reciprocals = [Q2(Fraction(1)) / r for r in roots if r.is_rational() and r.a != 0]
    if len(reciprocals) == len(roots):
        fillers.append([to_tree(r) for r in reciprocals])
    return Built(show.roots_latex(roots, t.variable), same, lambda c: show.roots_latex(c, t.variable), equal,
                 fillers=fillers)


def _build_coefficient(t, env):
    given, power = t.sub("given", env), _exact(t.sub("power", env))
    if power is None or not power.is_rational() or power.a.denominator != 1 or power.a < 1:
        raise Bad("the power is not a whole number")
    if not _need_work(given):
        raise Skip
    try:
        poly = exact.to_poly(given)
    except (NotRational, TooBig):
        raise Bad("the expression is not a polynomial") from None
    p = int(power.a)

    def coefficient(k):
        return poly.t.get(((t.variable, k),) if k else (), Fraction(0))

    wanted = coefficient(p)
    if wanted == 0 or abs(wanted) > 99_999 or wanted.denominator > 99 or poly.degree() < p:
        raise Skip
    model = t.sub("answer", env)
    _agrees(model, number(wanted), "coefficient")
    fillers = [[number(coefficient(k))] for k in (p - 1, p + 1) if coefficient(k) not in (0, wanted)]
    fillers += _number_fillers(Q2(wanted), model)
    return _value_built(Q2(wanted), float(wanted), model, fillers)


def _build_evaluate(t, env):
    given, model = t.sub("given", env), t.sub("answer", env)
    if variables(given):
        raise Bad("an expression to evaluate must be only numbers")
    float_value = number_of(given)
    if float_value is None:
        raise Skip
    # An exact number where there is one; otherwise (a logarithm, say) the model's form, which must agree.
    key_q2 = _exact(given)
    answer_value = number_of(model)
    if answer_value is None or not close(answer_value, float_value, 1e-9):
        raise Bad("the model's value disagrees with the one worked out in code")
    if key_q2 is not None and (abs(key_q2.a.numerator) > 9999 or key_q2.a.denominator > 99):
        raise Skip
    return _value_built(key_q2, float_value, model, _number_fillers(key_q2, model))


def _build_equivalent(t, env):
    given = t.sub("given", env)
    equals, differs = [], []
    for tree in t.equivalents:
        candidate = show.substitute(tree, env)
        if not equivalent(candidate, given):
            raise Bad("an expression said to be equal to the original is not")
        equals.append(candidate)
    for _, items in t.mistakes:
        candidate = show.substitute(items[0], env)
        if not equivalent(candidate, given):
            differs.append(candidate)
    for candidate in _mutations(given):
        if not equivalent(candidate, given):
            differs.append(candidate)
    return Built("", lambda c: equivalent(c[0], given), lambda c: show.as_written(c[0]), _same_tree,
                 candidates=[(equals, differs)])


BUILDERS = {
    "expand": _build_expand, "factorise": _build_factorise, "simplify": _build_simplify,
    "derivative": _build_derivative, "derivative_at": _build_derivative_at, "integral": _build_integral,
    "definite_integral": _build_definite_integral, "roots": _build_roots, "coefficient": _build_coefficient,
    "evaluate": _build_evaluate, "equivalent": _build_equivalent,
}


# Versions, options and questions.

def _text(builder, candidate):
    try:
        return builder.show(candidate)
    except (Unsupported, ZeroDivisionError, NotRational, TooBig, RecursionError, ValueError):
        return None


def _options(t, built, env):
    """Four options for a multiple choice question: the key, then wrong ones. Skip if there are not enough."""
    options = [{"text": f"${built.key}$", "correct": True}]
    chosen = []
    # The model's likely mistakes first, then what code can make. All are tried the same way.
    pool = [(why, [show.substitute(tree, env) for tree in items]) for why, items in t.mistakes]
    pool += [("", candidate) for candidate in built.fillers]

    for item in built.extra:
        if len(options) < 4 and item["text"] != built.key:
            options.append({"text": f"${item['text']}$", "correct": False, "why": item["why"]})
    for why, candidate in pool:
        if len(options) == 4:
            break
        try:
            if built.same(candidate):
                continue
        except (Unsupported, ZeroDivisionError, NotRational, TooBig, RecursionError, ValueError):
            continue
        text = _text(built, candidate)
        if not text or text == built.key or f"${text}$" in (o["text"] for o in options):
            continue
        if any(built.equal(candidate, other) for other in chosen):
            continue
        chosen.append(candidate)
        options.append({"text": f"${text}$", "correct": False, **({"why": why} if why else {})})
    if len(options) < 4:
        raise Skip
    return options


def _maq_options(built, rng, given_text):
    """Five options for "which are equal to...": two or three that are, and the rest that are not."""
    equals, differs = built.candidates[0]
    seen = {given_text}
    right = []
    for tree in equals:
        text = built.show([tree])
        if text not in seen:
            seen.add(text)
            right.append(text)
    if len(right) < 2:
        raise Skip
    count = 2 if len(right) == 2 else rng.choice((2, 3))
    right = right[:count]
    wrong = []
    for tree in differs:
        text = built.show([tree])
        if text not in seen and not any(equivalent(tree, other) for other, _ in wrong):
            seen.add(text)
            wrong.append((tree, text))
        if len(wrong) == 5 - count:
            break
    if len(wrong) < 5 - count:
        raise Skip
    return [{"text": f"${text}$", "correct": True} for text in right] + \
           [{"text": f"${text}$", "correct": False} for _, text in wrong]


def _fill(text, printed, env, answer=None):
    """Put each expression where its {name} stands: inside maths as it is, outside in dollar signs of its own."""
    shown = dict(printed)
    if answer is not None:
        shown["answer"] = answer

    def number_text(match):
        return f"${show.fraction_text(env[match[1]])}$"

    def inside(span):
        return SLOT.sub(lambda m: shown[m[1]], span)

    def outside(chunk):
        return SLOT.sub(lambda m: f"${shown[m[1]]}$", PARAMETER_MARK.sub(number_text, chunk))

    parts, last = [], 0
    for match in MATHS.finditer(text):
        parts += [outside(text[last : match.start()]), inside(match[0])]
        last = match.end()
    parts.append(outside(text[last:]))
    return "".join(parts)


def build(t, env, seed=0):
    """One version: (question, solution, options, kind, answer text). Raises Skip or Bad."""
    built = BUILDERS[t.relation](t, env)
    rng = random.Random(f"{seed}:{sorted(env.items())}")
    printed = t.printed(env)
    if t.relation != "equivalent" and printed["given"] == built.key:
        # The question would show its own answer: "Evaluate 53" when the sum was meant to be shown. This
        # is what a template whose given expression is only parameters comes to once they are filled in.
        raise Skip
    if t.relation == "equivalent":
        options, kind = _maq_options(built, rng, printed["given"]), "maq"
        answer = ""
    else:
        options, kind = _options(t, built, env), "mcq"
        answer = built.key
    question = _fill(t.data["stem"], printed, env)
    solution = _fill(t.data["solution"], printed, env, answer or None)
    if BIG_NUMBER.search(question) or any(BIG_NUMBER.search(o["text"]) for o in options):
        raise Skip
    if checks.structure_problem(kind, question, options):
        raise Skip
    if kind == "mcq" and checks._length_gives_it_away(options):
        raise Skip
    if maths_problem(question, solution, *(o["text"] for o in options), *(o.get("why", "") for o in options)):
        raise Bad("maths that cannot be shown")
    return {"question": question, "solution": solution, "options": options, "kind": kind, "answer": answer, "env": env}


def versions_of(data, seed=1):
    """Every usable version, after checking the template. Raises Bad."""
    t = Template(data)
    good, questions = [], set()
    for env in t.combinations(seed):
        if not t.allowed(env):
            continue
        try:
            version = build(t, env, seed)
        except Skip:
            continue
        if version["question"] not in questions:
            questions.add(version["question"])
            good.append(version)
    if len(good) < FEWEST_VERSIONS:
        raise Bad("fewer than ten usable versions")
    return good


def draw(data, count, seed=None):
    """Up to `count` different versions, chosen at random from every usable one."""
    good = versions_of(data)
    random.Random(seed).shuffle(good)
    return good[:count]


def sample(data, count=3, seed=1):
    good = versions_of(data)
    random.Random(seed).shuffle(good)
    return good[:count]


def options_for(data, version, rng=None):
    return version["options"]
