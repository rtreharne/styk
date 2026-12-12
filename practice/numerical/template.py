"""Check a template against every allowed set of values, and fill in versions of it."""

import itertools
import math
import random
import re

from courses.templatetags.richtext import maths_problem
from practice.numerical.formula import Bad, Boundary, evaluate, holds
from practice.numerical.units import CONSTANTS, KINDS, UNITS, ZERO_OK

PLACEHOLDER = re.compile(r"\[\[([A-Za-z_]\w*)\]\]")
MATHS = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$", re.S)
MOST_COMBINATIONS = 5_000
FEWEST_VERSIONS = 10
_UNSET = re.compile(r"[⁰¹²³⁴-⁹⁺⁻₀-₉µμ×°Ωα-ωΔ√≈≤≥±]")
_WORD_MATHS = re.compile(r"\b(lambda|phi|theta|sqrt)\b|[\^_]|\b[A-Za-z]\d\b")
_BARE_UNIT = re.compile(r"(\d|\bin)\s+(m|cm|mm|nm|km|s|ms|Hz|kHz|MHz|GHz|rad|N|J|W|V|A|kg|Pa)\b(?!\w)")
_POINT = re.compile(r"\b[Pp]oints? [A-Z]\b")
_UNSEEN = re.compile(r"\b(the (notes|material|diagram|figure|graph)|shown (above|below))\b", re.I)
_ASKS = re.compile(r"\b(calculate|find|determine|work out|how many|what is|what are)\b", re.I)
# Words that would repeat the unit the program already writes after a value.
_UNIT_WORDS = {"rad": "radians?", "°": "degrees?", "m": "metres?", "Hz": "hertz", "s": "seconds?",
               "mm": "millimetres?", "cm": "centimetres?", "nm": "nanometres?"}


def check_text(text):
    """Everything scientific must be LaTeX."""
    if any(ord(c) < 32 and c != "\n" for c in text):
        raise Bad("control characters in the text")
    if any(not segment.isascii() for segment in MATHS.findall(text)):
        raise Bad("Unicode symbol inside maths")
    prose = MATHS.sub(" ", text)
    if "$" in prose or "\\" in prose:
        raise Bad("LaTeX outside dollar signs")
    prose = PLACEHOLDER.sub(" ", prose)
    if _UNSET.search(prose):
        raise Bad("symbol or unit not written as LaTeX")
    if _BARE_UNIT.search(prose):
        raise Bad("unit not written as LaTeX")
    if _POINT.search(prose):
        raise Bad("point label not written as LaTeX")
    if _WORD_MATHS.search(prose):
        raise Bad("maths written as plain text")


def number(x, figures=6):
    if x == 0:
        return "0"
    x = float(f"{x:.{figures}g}")
    if 1e-3 <= abs(x) < 1e5:
        shown = f"{x:.10f}".rstrip("0").rstrip(".")
        return shown
    mantissa, power = f"{x:.{figures - 1}e}".split("e")
    return f"{mantissa.rstrip('0').rstrip('.')} \\times 10^{{{int(power)}}}"


def quantity(x, unit, figures=6):
    """A value with its unit as LaTeX, without dollar signs."""
    shown, latex = number(x, figures), UNITS[unit][2]
    if not unit:
        return shown
    if unit == "°":
        # A power of ten already has a ^, which cannot take a second.
        return (r"\left(" + shown + r"\right)" if "^" in shown else shown) + r"^{\circ}"
    if unit == "%":
        return shown + r"\%"
    return shown + r"\,\mathrm{" + latex + "}"


def fill(text, values, units):
    """Put values where the placeholders are, in dollar signs of their own outside maths."""
    def value(match):
        if match[1] not in values:
            raise Bad("a placeholder has no value")
        return quantity(values[match[1]], units[match[1]])

    def inside(segment):
        def one(match):
            shown = value(match)
            # A power applies to the whole quantity, not just to its unit.
            if segment[match.end():].lstrip().startswith("^") and not shown.replace(".", "").isdigit():
                shown = r"\left(" + shown + r"\right)"
            # 3[[v]] must not read as one number.
            return (r" \times " if re.search(r"\d\s*$", segment[: match.start()]) else "") + shown

        return PLACEHOLDER.sub(one, segment)

    parts, last = [], 0
    for match in MATHS.finditer(text):
        parts += [PLACEHOLDER.sub(lambda m: f"${value(m)}$", text[last : match.start()]), inside(match[0])]
        last = match.end()
    parts.append(PLACEHOLDER.sub(lambda m: f"${value(m)}$", text[last:]))
    return "".join(parts)


def _si(value, unit):
    factor, dimension, _ = UNITS[unit]
    return value * factor, dimension


def _plausible(si_value, kind):
    _, low, high = KINDS[kind]
    if si_value == 0 and kind in ZERO_OK:
        return True
    # A little slack, so that a limit given exactly is not lost to rounding.
    return low - abs(low) * 1e-9 <= si_value <= high + abs(high) * 1e-9


def _choices(variable):
    low, high, step = variable["low"], variable["high"], variable["step"]
    if not all(map(math.isfinite, (low, high, step))) or not (step > 0 and high >= low):
        raise Bad("a variable has an impossible range")
    count = int(round((high - low) / step)) + 1
    if count > 100_000:
        raise Bad("a variable has too many values")
    return [float(f"{low + i * step:.10g}") for i in range(count)]


class _Template:
    def __init__(self, data):
        self.data = data
        self.variables = data["variables"]
        self.derived = data["derived"]
        items = [*self.variables, *self.derived]
        names = [i["name"] for i in items]
        if len(set(names)) != len(names):
            raise Bad("a variable name used twice")
        if set(names) & set(CONSTANTS):
            raise Bad("a variable named like a constant the program supplies")
        if not self.variables:
            raise Bad("no variables")
        for item in [*items, {"unit": data["answer_unit"], "kind": data["answer_kind"]}]:
            if item["unit"] not in UNITS or item["kind"] not in KINDS:
                raise Bad("unknown unit or kind of quantity")
            if UNITS[item["unit"]][1] != KINDS[item["kind"]][0]:
                raise Bad("unit does not suit the kind of quantity")
        self.units = {i["name"]: i["unit"] for i in items}
        self.shown = set(PLACEHOLDER.findall(data["stem"]))
        if not self.shown <= set(names):
            raise Bad("the question shows an unknown value")

    def instance(self, chosen):
        """All values for one choice of the variables, or None if a constraint rules it out."""
        values = dict(chosen)
        si = {n: _si(v, self.units[n]) for n, v in values.items()}
        for item in self.derived:
            value, dimension, _ = evaluate(item["formula"], si)
            factor, wanted, _ = UNITS[item["unit"]]
            if any(abs(a - b) > 1e-9 for a, b in zip(dimension, wanted)):
                raise Bad("units are wrong for a derived value")
            value /= factor
            # Rounded as shown, so that the answer follows from what the student reads.
            if item["name"] in self.shown:
                value = float(f"{value:.3g}")
            values[item["name"]] = value
            si[item["name"]] = _si(value, item["unit"])
        if not all(holds(rule, si) for rule in self.data["constraints"]):
            return None
        return values, si

    def solve(self, si, formula):
        value, dimension, used = evaluate(formula, si)
        factor, wanted, _ = UNITS[self.data["answer_unit"]]
        if any(abs(a - b) > 1e-9 for a, b in zip(dimension, wanted)):
            raise Bad("units of the formula do not match the answer unit")
        return value / factor, used

    def uses(self, used, si):
        """The shown values an answer rests on, following derived values that are not shown."""
        steps = {d["name"]: d["formula"] for d in self.derived}
        pending, found = list(used), set()
        while pending:
            name = pending.pop()
            if name in steps and name not in self.shown:
                pending += evaluate(steps[name], si)[2]
            elif name not in CONSTANTS:
                found.add(name)
        return found


def _check_wording(data, template):
    check_text(data["stem"])
    check_text(data["solution"])
    for mistake in data["mistakes"]:
        check_text(mistake["why"])
    if _UNSEEN.search(data["stem"]):
        raise Bad("refers to something the student cannot see")
    if len(_ASKS.findall(data["stem"])) > 1:
        raise Bad("asks for more than one thing")
    for text in (data["stem"], data["solution"]):
        for match in PLACEHOLDER.finditer(text):
            unit = template.units.get(match[1])
            if not unit:
                continue
            written = [re.escape(UNITS[unit][2])] + ([_UNIT_WORDS[unit]] if unit in _UNIT_WORDS else [])
            pattern = rf"\s*(?:in\s+)?\$?\s*(?:\\[,;]\s*)?(?:\\(?:mathrm|text)\{{)?(?:{'|'.join(written)})(?![A-Za-z])"
            if re.match(pattern, text[match.end():]):
                raise Bad("unit written twice")


def versions_of(data, seed=1):
    """Every usable version as (values, answer), after checking the template. Raises Bad."""
    template = _Template(data)
    _check_wording(data, template)
    spaces = [_choices(v) for v in template.variables]
    for variable, space in zip(template.variables, spaces):
        if not all(_plausible(_si(x, variable["unit"])[0], variable["kind"]) for x in (space[0], space[-1])):
            raise Bad(f"implausible range for a {variable['kind'].replace('_', ' ')}")
    names = [v["name"] for v in template.variables]
    rng = random.Random(seed)
    if math.prod(map(len, spaces)) <= MOST_COMBINATIONS:
        combinations = itertools.product(*spaces)
    else:
        # The extremes first, since that is where a template usually goes wrong.
        corners = itertools.islice(itertools.product(*((s[0], s[-1]) for s in spaces)), 256)
        combinations = itertools.chain(corners, ([rng.choice(s) for s in spaces] for _ in range(MOST_COMBINATIONS)))
    good = []
    for combination in combinations:
        try:
            made = template.instance(dict(zip(names, combination)))
            if made is None:
                continue
            values, si = made
            answer, used = template.solve(si, data["formula"])
        except Boundary:
            continue
        for item in template.derived:
            if not _plausible(si[item["name"]][0], item["kind"]):
                raise Bad(f"some values give an implausible {item['kind'].replace('_', ' ')}")
        if answer <= 0:
            raise Bad("the answer is zero or negative for some values")
        if not _plausible(_si(answer, data["answer_unit"])[0], data["answer_kind"]):
            raise Bad(f"some values give an implausible {data['answer_kind'].replace('_', ' ')} as the answer")
        if not good and template.uses(used, si) != template.shown:
            raise Bad("the answer does not use exactly the values the question shows")
        good.append((values, answer))
    if len(good) < FEWEST_VERSIONS:
        raise Bad("fewer than ten usable versions")
    return good


def filled(data, values, answer):
    """One version as the creator, and later the student, reads it."""
    template = _Template(data)
    units = template.units
    _, si = template.instance({v["name"]: values[v["name"]] for v in template.variables})
    mistakes = []
    for mistake in data["mistakes"]:
        try:
            wrong = template.solve(si, mistake["formula"])[0]
        except Bad:
            continue
        if abs(wrong - answer) > 0.02 * abs(answer):
            mistakes.append({"why": mistake["why"], "value": wrong,
                             "answer": "$" + quantity(wrong, data["answer_unit"], 3) + "$"})
    version = {
        "question": fill(data["stem"], values, units),
        "answer": answer,
        "shown_answer": "$" + quantity(answer, data["answer_unit"], 3) + "$",
        "solution": fill(data["solution"], values, units),
        "mistakes": mistakes,
    }
    if maths_problem(version["question"], version["solution"], *(m["why"] for m in mistakes)):
        raise Bad("maths that cannot be shown")
    return version


def sample(data, count=3, seed=1):
    """The versions with the smallest and largest answers, and some from between."""
    good = versions_of(data)
    ordered = sorted(good, key=lambda item: item[1])
    chosen = [ordered[0], ordered[-1]]
    rng = random.Random(seed)
    chosen += rng.sample(ordered[1:-1], min(count - 2, len(ordered) - 2))
    return [filled(data, values, answer) for values, answer in chosen[:count]]


# How many times larger or smaller than the answer a wrong option may be.
MOST_APART = 1_000


def options_for(data, version, rng=random):
    """Four options: the answer, the results of likely mistakes, then other near misses.

    All are worked out here and written alike, so that none stands out by its form.
    """
    unit, answer = data["answer_unit"], version["answer"]

    def shown(value):
        return "$" + quantity(value, unit, 3) + "$"

    options = [{"text": shown(answer), "correct": True}]
    values = [answer]

    def offer(value, why=""):
        # One of an absurd size would be ruled out at a glance, whatever mistake leads to it.
        if len(options) == 4 or not (math.isfinite(value) and answer / MOST_APART <= value <= answer * MOST_APART):
            return
        # Far enough apart that no two could both pass for the answer.
        if any(abs(value - other) <= 0.04 * abs(other) for other in values):
            return
        if shown(value) in (o["text"] for o in options):
            return
        values.append(value)
        options.append({"text": shown(value), "correct": False, **({"why": why} if why else {})})

    for mistake in version["mistakes"]:
        offer(mistake["value"], mistake["why"])
    # The closest misses first.
    for factors in ((2, 0.5, 1.5, 0.75), (10, 0.1, 4, 0.25)):
        for factor in rng.sample(factors, len(factors)):
            offer(answer * factor)
    return options


def draw(data, count, seed=None):
    """Up to `count` different versions, chosen at random from every usable one."""
    good = versions_of(data)
    random.Random(seed).shuffle(good)
    made, seen = [], set()
    for values, answer in good:
        version = filled(data, values, answer)
        if version["question"] not in seen:
            seen.add(version["question"])
            made.append(version)
        if len(made) == count:
            break
    return made
