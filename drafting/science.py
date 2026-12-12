"""Whether text has maths in it, which decides how the model is asked to write, and whether maths
in drafted text is written so that STYK can show it."""

import re

from courses.templatetags.richtext import _blocks, _spans, has_maths, maths_problem

_SIGNS = re.compile(r"[α-ωΔΘΛΣΦΨΩ√∝≈≤≥±∑∫⁻²³]|\^\{?-?\d")


def looks_mathematical(text):
    return has_maths(text) or len(_SIGNS.findall(text)) >= 3


def block_is_mathematical(block):
    return any(looks_mathematical(f"{o.text}\n{o.notes}") for o in block.objectives.all())


# Maths typed as plain text, outside dollar signs and code: v^2, v_0, x0, F = ma, v-bar, ², Δ, ×.
_PLAIN = [
    (re.compile(r"\w[\^_]\{?\w"), "a power or subscript typed as text"),
    (re.compile(r"\b[a-z]\d\b"), "a subscript typed as text"),
    (re.compile(r"\w\s*=\s*\S"), "an equation typed as text"),
    (re.compile(r"\b\w-bar\b"), "a bar typed as text"),
    (re.compile(r"[⁰¹²³⁴-⁹⁺⁻₀-₉×÷√≈≠≤≥±∝α-ωΔΘΛΣΦΨΩµ°]"), "a symbol not written as LaTeX"),
]


def plain_maths(text):
    """Why some maths in this text is not written as LaTeX STYK can show, or None."""
    if problem := maths_problem(text):
        return problem
    for kind, content, *_ in _blocks(text):
        if kind == "code":
            continue
        prose = " ".join(part for span, part, _ in _spans(content) if span == "text")
        for pattern, why in _PLAIN:
            if pattern.search(prose):
                return why
    return None
