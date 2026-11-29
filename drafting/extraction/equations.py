"""Word and PowerPoint equations (OMML) as LaTeX between dollar signs.

Only what STYK can display is produced. An equation that cannot be converted keeps its bare
characters and is counted, so the creator can be told.
"""

import unicodedata

from courses.maths import ACCENTS, FUNCTIONS, GREEK, MathsError, OPERATORS, to_mathml

M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"

_ESCAPED = {c: "\\" + c for c in "{}%#&_$"}
# Command names for characters typed straight into an equation.
_COMMANDS = {}
for _name, _char in list(GREEK.items()) + list(OPERATORS.items()):
    if len(_name) > 1 and _name.isalpha():
        _COMMANDS.setdefault(_char, "\\" + _name + " ")
_COMMANDS.update({"−": "-", "∘": "\\circ ", "°": "^{\\circ}", "∞": "\\infty ", "∂": "\\partial ",
                  "ℏ": "\\hbar ", "∑": "\\sum ", "∏": "\\prod ", "\\": " ", "^": " ", "~": "\\sim ",
                  " ": "\\,", " ": "\\,", "⁡": "", "​": ""})
_ACCENT_MARKS = {"⃗": "vec", "̂": "hat", "̄": "bar", "̅": "overline", "̇": "dot",
                 "̈": "ddot", "̃": "tilde", **{mark: name for name, mark in ACCENTS.items()}}
_FENCES = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "{": "\\{", "}": "\\}", "‖": "\\|",
           "⟨": "\\langle ", "⟩": "\\rangle ", "⌊": "\\lfloor ", "⌋": "\\rfloor ",
           "⌈": "\\lceil ", "⌉": "\\rceil ", "": "."}


def _characters(text, upright):
    out = []
    for char in text:
        # PowerPoint stores italic letters as separate mathematical characters.
        if "\U0001d400" <= char <= "\U0001d7ff":
            char = unicodedata.normalize("NFKC", char)
        if char == " ":
            out.append("\\," if upright else " ")
        else:
            out.append(_ESCAPED.get(char) or _COMMANDS.get(char, char))
    return "".join(out)


def _value(element, path, default):
    found = element.find("/".join(M + part for part in path.split("/")))
    return default if found is None else found.get(M + "val", "")


def _run(element):
    text = "".join(t.text or "" for t in element.iter() if t.tag.endswith("}t"))
    properties = element.find(M + "rPr")
    plain = ordinary = False
    if properties is not None:
        ordinary = properties.find(M + "nor") is not None
        plain = _value(properties, "sty", "") == "p"
    if ordinary:
        return "\\text{" + "".join(_ESCAPED.get(c, c) for c in text if c != "\\") + "}"
    if not plain or not any(c.isalpha() and c.isascii() for c in text):
        return _characters(text, plain)
    if text.strip() in FUNCTIONS:
        return f"\\{text.strip()} "
    return "\\mathrm{" + _characters(text, True) + "}"


def _children(element):
    return "".join(_convert(child) for child in element)


def _part(element, name):
    child = element.find(M + name)
    return "" if child is None else _children(child).strip()


def _convert(element):
    if not element.tag.startswith(M):
        return ""
    tag = element.tag[len(M):]
    if tag == "r":
        return _run(element)
    if tag.endswith("Pr"):
        return ""
    if tag == "f":
        top, bottom = _part(element, "num"), _part(element, "den")
        if _value(element, "fPr/type", "bar") in ("lin", "skw"):
            return f"{{{top}}}/{{{bottom}}}"
        return f"\\frac{{{top}}}{{{bottom}}}"
    if tag in ("sSub", "sSup", "sSubSup", "sPre"):
        base = _part(element, "e")
        low = f"_{{{_part(element, 'sub')}}}" if tag != "sSup" else ""
        high = f"^{{{_part(element, 'sup')}}}" if tag != "sSub" else ""
        if tag == "sPre":
            return f"{{}}{low}{high}{{{base}}}"
        return f"{{{base}}}{low}{high}" if len(base) > 1 and not base.startswith("\\") else f"{base}{low}{high}"
    if tag == "rad":
        degree, body = _part(element, "deg"), _part(element, "e")
        return f"\\sqrt[{degree}]{{{body}}}" if degree else f"\\sqrt{{{body}}}"
    if tag == "d":
        opening = _value(element, "dPr/begChr", "(")
        closing = _value(element, "dPr/endChr", ")")
        separator = _characters(_value(element, "dPr/sepChr", "|") or ",", False)
        inside = f" {separator} ".join(_children(e).strip() for e in element.findall(M + "e"))
        return f"\\left{_FENCES.get(opening, '(')} {inside} \\right{_FENCES.get(closing, ')')}"
    if tag == "func":
        return f"{_part(element, 'fName')} {_part(element, 'e')}"
    if tag == "nary":
        mark = _characters(_value(element, "naryPr/chr", "∫"), False).strip()
        mark = "\\int" if mark == "∫" else mark
        low, high = _part(element, "sub"), _part(element, "sup")
        return mark + (f"_{{{low}}}" if low else "") + (f"^{{{high}}}" if high else "") + " " + _part(element, "e")
    if tag == "acc":
        name = _ACCENT_MARKS.get(_value(element, "accPr/chr", "̂"), "hat")
        return f"\\{name}{{{_part(element, 'e')}}}"
    if tag == "bar":
        body = _part(element, "e")
        return f"\\overline{{{body}}}" if _value(element, "barPr/pos", "bot") == "top" else body
    if tag in ("limLow", "limUpp"):
        mark = "_" if tag == "limLow" else "^"
        return f"{_part(element, 'e')}{mark}{{{_part(element, 'lim')}}}"
    if tag in ("m", "eqArr"):
        # STYK cannot display matrices: raising here leaves the characters and a warning.
        raise MathsError("matrices and aligned equations are not supported")
    return _children(element)


class Equations:
    """Converts a document's equations and remembers how many it could not."""

    def __init__(self):
        self.failed = 0

    def inline(self, element, display=False):
        try:
            latex = " ".join(_convert(element).split())
            if not latex:
                return ""
            to_mathml(latex, display)
        except (MathsError, RecursionError):
            self.failed += 1
            return "".join(t.text or "" for t in element.iter() if t.tag.endswith("}t"))
        return f"$${latex}$$" if display else f"${latex}$"

    def block(self, paragraph):
        """An m:oMathPara: one or more equations on lines of their own."""
        return " ".join(self.inline(e, display=True) for e in paragraph.iter(M + "oMath"))

    def warnings(self):
        if not self.failed:
            return []
        return [f"{self.failed} equation(s) could not be converted. Check the notes where they should be."]
