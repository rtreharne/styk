"""Read a typed number and mark it. Code only: no model, and nothing is evaluated."""

import math
import re

from practice.numerical.units import UNITS

# How far from the answer is still right, as a share of it.
TOLERANCE = 0.01
MAX_CHARS = 40
HOW = "Give just the number, such as 0.25, 3.2e-4 or 3.2 x 10^-4."

_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_NUMBER = re.compile(
    r"(?P<mantissa>[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|[+-]?\.\d+)"
    r"(?:(?:e|[x*×·]10\^?)(?P<power>[+-]?\d{1,3}))?"
)
_BARE_POWER = re.compile(r"10\^(?P<power>[+-]?\d{1,3})")


class Unreadable(ValueError):
    pass


def _without_unit(text, unit):
    """The unit is shown beside the box, so one typed anyway is not an error."""
    if not unit:
        return text
    spellings = {unit, unit.replace(" ", ""), unit.replace("^", ""), unit.replace("^", "").replace(" ", "")}
    if "^-1" in unit:
        first, _, rest = unit.partition(" ")
        spellings.add(f"{first}/{rest.replace('^-1', '').replace('^-2', '^2')}".replace(" ", ""))
    for spelling in sorted(spellings, key=len, reverse=True):
        if spelling and text.endswith(spelling):
            return text[: -len(spelling)].rstrip()
    return text


def read(text, power="", unit=""):
    """(value, significant figures, half of the last place typed). Raises Unreadable."""
    text = _without_unit(str(text).strip()[:MAX_CHARS], unit)
    # "10⁻⁴" means the same as "10^-4".
    text = re.sub(r"10([⁻⁺]?[⁰¹²³⁴-⁹]+)", lambda m: "10^" + m[1].translate(_SUPERSCRIPTS), text)
    text = re.sub(r"[\s()]", "", text.replace("−", "-").replace("–", "-").replace("X", "x").replace("E", "e"))
    power = re.sub(r"\s", "", str(power).replace("−", "-"))[:5]
    if power and not re.fullmatch(r"[+-]?\d{1,3}", power):
        raise Unreadable("The power of ten must be a whole number.")
    if bare := _BARE_POWER.fullmatch(text):
        mantissa, exponent = "1", int(bare["power"])
    elif found := _NUMBER.fullmatch(text):
        mantissa, exponent = found["mantissa"].replace(",", ""), int(found["power"] or 0)
        if power and found["power"]:
            raise Unreadable("Give the power of ten once.")
    else:
        raise Unreadable(HOW)
    exponent += int(power or 0)
    value = float(f"{mantissa}e{exponent}")
    if not math.isfinite(value):
        raise Unreadable(HOW)
    digits = mantissa.lstrip("+-")
    # Zeros ending a whole number may only be holding places.
    significant = digits.replace(".", "").lstrip("0")
    if "." not in digits:
        significant = significant.rstrip("0")
    places = len(digits.partition(".")[2])
    return value, len(significant), 0.5 * 10.0 ** (exponent - places)


def is_right(typed, answer):
    value, figures, half_place = typed
    error = abs(value - answer)
    if error <= TOLERANCE * abs(answer):
        return True
    # A correctly rounded answer, to two figures or more.
    return figures >= 2 and error <= half_place * 1.000001


def feedback(question, response):
    """What to say about a submitted answer, as lines of text that may hold maths."""
    unit, answer = question.numeric["unit"], question.numeric["answer"]
    try:
        typed = read(response, unit=unit)
    except Unreadable:
        return []
    if is_right(typed, answer):
        if typed[1] > 4 or (typed[1] == 1 and abs(typed[0] - answer) > 1e-9 * abs(answer)):
            return ["In an exam, give 2 or 3 significant figures, to match the values in the question."]
        return []
    for mistake in question.numeric["mistakes"]:
        if is_right(typed, mistake["value"]):
            return [mistake["why"]]
    if typed[0] and answer and abs(math.log10(abs(typed[0] / answer)) % 1) < 0.004:
        return ["The digits look right but the power of ten does not. Check the unit conversions."]
    return []


def unit_label(unit):
    """The unit beside the answer box."""
    if unit in ("", "%", "°"):
        return unit
    return "$\\mathrm{" + UNITS[unit][2] + "}$"
