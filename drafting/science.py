"""Whether text has maths in it, which decides how the model is asked to write."""

import re

from courses.templatetags.richtext import has_maths

_SIGNS = re.compile(r"[α-ωΔΘΛΣΦΨΩ√∝≈≤≥±∑∫⁻²³]|\^\{?-?\d")


def looks_mathematical(text):
    return has_maths(text) or len(_SIGNS.findall(text)) >= 3


def block_is_mathematical(block):
    return any(looks_mathematical(f"{o.text}\n{o.notes}") for o in block.objectives.all())
