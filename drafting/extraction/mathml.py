"""Presentation MathML, as on OpenStax and other sites that give no LaTeX, as LaTeX between dollars.

Our own converter over a listed set of elements, like the one for Word equations. Anything else is
refused, never patched up: the equation keeps its bare characters and is counted, so the creator is
told. The result must convert with courses.maths before it is used.
"""

import re

from courses.maths import FUNCTIONS, MathsError, to_mathml
from drafting.extraction.equations import _ESCAPED, _characters

# Marks written over a symbol, and the accents STYK can show for them.
_OVER = {"-": "bar", "−": "bar", "→": "vec", "⃗": "vec", "^": "hat", "ˆ": "hat", "̂": "hat", "¯": "bar", "‾": "bar",
         "̄": "bar", "˙": "dot", "̇": "dot", "¨": "ddot", "̈": "ddot", "~": "tilde", "˜": "tilde",
         "̃": "tilde"}
_FENCES = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "{": "\\{", "}": "\\}", "‖": "\\|",
           "⟨": "\\langle ", "⟩": "\\rangle ", "": "."}
# Containers whose children are simply read in order.
_ROWS = {"math", "mrow", "mstyle", "mpadded", "merror", "menclose", "none"}
# Read in order only within a table's own rows (see _only_table); a table anywhere else is refused.
_CELLS = {"mtr", "mlabeledtr", "mtd"}
_IGNORED = {"annotation", "annotation-xml", "mphantom", "mprescripts", "malignmark", "maligngroup"}


class Node:
    def __init__(self, tag, attrs):
        self.tag, self.attrs, self.children = tag, attrs, []

    def text(self):
        return "".join(c if isinstance(c, str) else "" if c.tag in _IGNORED else c.text() for c in self.children)

    def elements(self):
        return [c for c in self.children if isinstance(c, Node) and c.tag not in _IGNORED]


def _tex_annotation(node):
    for child in node.children:
        if isinstance(child, Node):
            if child.tag == "annotation" and "tex" in (child.attrs.get("encoding") or "").lower():
                return " ".join(child.text().split())
            if found := _tex_annotation(child):
                return found
    return ""


def _group(latex):
    latex = latex.strip()
    return latex if len(latex) == 1 else "{" + latex + "}"


def _token(node):
    # Some pages write the degree sign as the ordinal indicator.
    text = " ".join(node.text().split()).replace("º", "°")
    if text in FUNCTIONS and node.tag in ("mi", "mtext"):
        return f"\\{text} "
    if node.tag == "mtext":
        return "\\text{" + "".join(_ESCAPED.get(c, c) for c in text if c != "\\") + "}" if text else ""
    if node.tag == "mi":
        upright = node.attrs.get("mathvariant") == "normal" or (len(text) > 1 and text.isalpha())
        letters = _characters(text, upright)
        return "\\mathrm{" + letters + "}" if upright and text.isascii() and text.isalpha() else letters
    if node.tag == "mspace":
        return "\\,"
    return _characters(text, False)


def _parts(node, count):
    parts = node.elements()
    if len(parts) != count:
        raise MathsError(f"<{node.tag}> needs {count} parts")
    return [convert(part) for part in parts]


def _grid(table, kind):
    """A table as an environment: rows split by a double backslash, cells by &. Empty rows are dropped."""
    rows = []
    for row in table.elements():
        if row.tag in ("mtr", "mlabeledtr"):
            rows.append(" & ".join(convert(cell) for cell in row.elements()))
    rows = [row for row in rows if row.strip(" &")]
    if not rows:
        raise MathsError("an empty table")
    return "\\begin{" + kind + "} " + " \\\\ ".join(rows) + " \\end{" + kind + "}"


def _is_table(node):
    return node is not None and node.tag == "mtable"


def _fence(node):
    return " ".join(node.text().split()) if node is not None and node.tag == "mo" else None


def _sequence(items):
    """Elements read in order. A table between brackets is a vector, matrix or binomial coefficient,
    and one after a left brace is a piecewise definition. A table anywhere else is refused."""
    out, i = [], 0
    while i < len(items):
        item = items[i]
        after = items[i + 1] if i + 1 < len(items) else None
        closing = items[i + 2] if i + 2 < len(items) else None
        table = _only_table(after) if after is not None else None
        if _fence(item) in ("(", "[") and table is not None and _fence(closing) in (")", "]"):
            out.append(_grid(table, "pmatrix"))
            i += 3
        elif _fence(item) == "{" and table is not None and _fence(closing) != "}":
            out.append(_grid(table, "cases"))
            i += 2
        else:
            out.append(convert(item))
            i += 1
    return "".join(out)


def convert(node):
    """LaTeX for one MathML element. Raises MathsError for anything outside the listed set."""
    tag = node.tag
    if tag in ("mi", "mn", "mo", "mtext", "ms", "mspace"):
        return _token(node)
    if tag in _ROWS or tag in _CELLS:
        return _sequence(node.elements())
    if tag == "semantics":
        first = node.elements()
        return convert(first[0]) if first else ""
    if tag == "msub":
        base, low = _parts(node, 2)
        return f"{_group(base)}_{{{low}}}"
    if tag == "msup":
        base, high = _parts(node, 2)
        return f"{_group(base)}^{{{high}}}"
    if tag == "msubsup":
        base, low, high = _parts(node, 3)
        return f"{_group(base)}_{{{low}}}^{{{high}}}"
    if tag == "mfrac":
        top, bottom = _parts(node, 2)
        # No bar: a binomial coefficient.
        if re.fullmatch(r"0+(\.0*)?(px|pt|em|ex)?", (node.attrs.get("linethickness") or "").strip()):
            return f"\\binom{{{top}}}{{{bottom}}}"
        return f"\\frac{{{top}}}{{{bottom}}}"
    if tag == "msqrt":
        return "\\sqrt{" + "".join(convert(child) for child in node.elements()) + "}"
    if tag == "mroot":
        body, degree = _parts(node, 2)
        return f"\\sqrt[{degree}]{{{body}}}"
    if tag in ("mover", "munder", "munderover"):
        parts = node.elements()
        if tag == "mover" and len(parts) == 2 and (mark := _OVER.get(parts[1].text().strip())):
            return f"\\{mark}{{{convert(parts[0])}}}"
        if tag == "munderover":
            base, low, high = _parts(node, 3)
            return f"{_group(base)}_{{{low}}}^{{{high}}}"
        base, other = _parts(node, 2)
        return f"{_group(base)}_{{{other}}}" if tag == "munder" else f"{_group(base)}^{{{other}}}"
    if tag == "mfenced":
        inner = node.elements()
        if (len(inner) == 1 and _is_table(inner[0]) and node.attrs.get("open", "(") in ("(", "[")
                and node.attrs.get("close", ")") in (")", "]")):
            return _grid(inner[0], "pmatrix")
        opening, closing = node.attrs.get("open", "("), node.attrs.get("close", ")")
        separator = (node.attrs.get("separators") or ",").strip()[:1] or ","
        inside = f"{separator} ".join(convert(child) for child in node.elements())
        return f"\\left{_FENCES.get(opening, '(')} {inside} \\right{_FENCES.get(closing, ')')}"
    if tag in _IGNORED:
        return ""
    raise MathsError(f"<{tag}> is not supported")


def _only_table(node):
    """The table an equation consists of, if that is all it is: rows of aligned equations."""
    while node.tag in _ROWS | {"semantics", "mtd"}:
        parts = node.elements()
        if len(parts) != 1:
            return None
        node = parts[0]
    return node if node.tag == "mtable" else None


def _stacked(table):
    """The rows of a table of equations, looking inside a row that holds only another such table."""
    for row in table.elements():
        if row.tag not in ("mtr", "mlabeledtr"):
            continue
        cells = row.elements()
        inner = _only_table(cells[0]) if len(cells) == 1 else None
        if inner is not None:
            yield from _stacked(inner)
        else:
            yield row


class Converter:
    """Converts a page's equations and remembers how many it could not."""

    def __init__(self):
        self.failed = 0

    def latex(self, node):
        display = node.attrs.get("display") == "block"
        try:
            if not _tex_annotation(node) and (table := _only_table(node)):
                # STYK cannot align equations, so each row becomes an equation of its own.
                rows = [row for row in (" ".join(convert(row).split()) for row in _stacked(table)) if row]
                for row in rows:
                    to_mathml(row, True)
                return " " + " ".join(f"$${row}$$" for row in rows) + " "
            latex = " ".join((_tex_annotation(node) or convert(node)).split())
            if not latex:
                return ""
            to_mathml(latex, display)
        except (MathsError, RecursionError):
            self.failed += 1
            return " ".join(node.text().split())
        return f" $${latex}$$ " if display else f" ${latex}$ "

    def warnings(self):
        if not self.failed:
            return []
        return [f"{self.failed} equation(s) on the page could not be converted. Check the notes where they should be."]
