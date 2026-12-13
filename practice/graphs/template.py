"""A graph template: a function with parameters, and what to ask about its graph.

The model writes the function; everything else (the windows, the figures, the wording, the key, the
wrong options and why each is wrong) is code. Drawing the parameters gives filled-in versions, each
an ordinary multiple-choice question with a figure.
"""

import itertools
import random
import re
from fractions import Fraction

from courses.templatetags.richtext import maths_problem
from drafting.science import plain_maths
from practice.algebra.evaluate import Undefined, value
from practice.algebra.expression import ParseError, parse, variables
from practice.graphs import asks, functions as fn
from practice.graphs.functions import Skip
from practice.numerical.formula import Bad

ENGINE = "graph"
ASK_NAMES = list(asks.ASKS)
PARAMETER_NAMES = set("pqrsuvw")
MOST_PARAMETERS = 3
LARGEST_VALUE = 12
MOST_COMBINATIONS = 400
# A template that does not make at least this many good questions is not kept.
FEWEST_VERSIONS = 6
COMPARISON = re.compile(r"(>=|<=|!=|==|>|<)")
SENTENCES = {"roots": "where the curve crosses the x axis", "y_intercept": "where it crosses the y axis",
             "turning_point": "its turning point", "asymptote": "its vertical asymptote",
             "match_equation": "which graph shows the equation", "match_graph": "which equation the graph shows",
             "transform": "which graph shows a transformation"}


def _tree(text, allowed, what):
    try:
        tree = parse(text).tree
    except ParseError:
        raise Bad(f"{what} cannot be read") from None
    if not variables(tree) <= allowed:
        raise Bad(f"{what} uses a letter that is not x or a parameter")
    return tree


class Template:
    def __init__(self, data):
        self.data = data
        if data.get("ask") not in ASK_NAMES:
            raise Bad("an unknown kind of graph question")
        items = data["parameters"]
        names = [p["name"] for p in items]
        if len(items) > MOST_PARAMETERS or len(set(names)) != len(names) or not set(names) <= PARAMETER_NAMES:
            raise Bad("parameters must have different names from p q r s u v w, and not many")
        for p in items:
            if not (isinstance(p["low"], int) and isinstance(p["high"], int)) or p["low"] > p["high"] \
                    or max(abs(p["low"]), abs(p["high"])) > LARGEST_VALUE:
                raise Bad("a parameter has an impossible range")
        self.parameters = {p["name"]: (p["low"], p["high"]) for p in items}
        allowed = set(self.parameters) | {fn.X}
        if len(data["function"]) > 120:
            raise Bad("the function is too long")
        self.function = _tree(data["function"], allowed, "the function")
        self.constraints = []
        for text in data["constraints"]:
            parts = COMPARISON.split(text)
            if len(parts) != 3:
                raise Bad("a constraint is not a single comparison")
            allowed_here = set(self.parameters)
            self.constraints.append((_tree(parts[0], allowed_here, "a constraint"), parts[1],
                                     _tree(parts[2], allowed_here, "a constraint")))

    def combinations(self, seed):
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
            found = [tuple(rng.choice(s) for s in spaces) for _ in range(MOST_COMBINATIONS)]
        for combination in dict.fromkeys(found):
            yield dict(zip(names, combination))

    def allowed(self, env):
        floats = {n: float(v) for n, v in env.items()}
        for left, mark, right in self.constraints:
            try:
                a, b = value(left, floats), value(right, floats)
            except Undefined:
                return False
            if not {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b, "==": a == b, "!=": a != b}[mark]:
                return False
        return True

    def build(self, env, index):
        """One question for these numbers, or Skip."""
        curve = asks.Curve.of(fn.fill(self.data["function"], {n: Fraction(v) for n, v in env.items()}))
        if self.data["ask"] != "transform":
            return asks.ASKS[self.data["ask"]](curve)
        moves = asks.transformations()
        for step in range(4):
            kind, amount = moves[(index + step * 5) % len(moves)]
            try:
                return asks.transform(curve, kind, amount)
            except Skip:
                continue
        raise Skip


def _wording_problem(question):
    texts = [question.stem, question.solution] + [o["text"] for o in question.options if o["text"]] + [
        o["why"] for o in question.options if o["why"]]
    return maths_problem(*texts) or next(filter(None, (plain_maths(t) for t in texts)), None)


def versions_of(data, limit, seed=1):
    """Up to `limit` different good versions, in a fixed order for this seed."""
    template = Template(data)
    found, seen = [], set()
    for index, env in enumerate(template.combinations(seed)):
        if not template.allowed(env):
            continue
        try:
            question = template.build(env, index)
        except (Skip, Bad):
            continue
        if _wording_problem(question):
            continue
        identity = (question.stem, repr(question.figure), tuple(o["text"] + repr(o.get("figure")) for o in question.options))
        if identity in seen:
            continue
        seen.add(identity)
        found.append({"question": question.stem, "solution": question.solution, "options": question.options,
                      "figure": question.figure, "kind": "mcq"})
        if len(found) >= limit:
            break
    return found


def sample(data, count=3, seed=1):
    """A few versions to look at. Bad if the template makes too few good questions."""
    found = versions_of(data, max(FEWEST_VERSIONS, count), seed)
    if len(found) < FEWEST_VERSIONS:
        raise Bad("too few good questions can be made from it")
    return found[:count]


def draw(data, count, seed=None):
    found = versions_of(data, count * 2)
    if len(found) < min(count, FEWEST_VERSIONS):
        raise Bad("too few good questions can be made from it")
    random.Random(seed).shuffle(found)
    return found[:count]


def options_for(data, version, rng=None):
    return version["options"]


def describe(data):
    """A line for the creator: what is asked and about which function."""
    return f"Graph: {SENTENCES[data['ask']]}, of y = {data['function']}"
