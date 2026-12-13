"""Turn the LaTeX that STYK supports into MathML, on the server.

Strict on purpose: anything not listed here is an error, never passed through or repaired. The
text comes from creators, models and uploads, so every character of it is escaped on the way out.
"""

import re
from html import escape

MAX_CHARS = 2_000
MAX_DEPTH = 20

_TOKEN = re.compile(r"\\(?:text|textrm)\s*\{(?:\\[$%&#_{}]|[^{}\\])*\}|\\[A-Za-z]+|\\.|\d+(?:\.\d+)?|\s+|.", re.S)

GREEK = dict(zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon "
    "phi chi psi omega varepsilon vartheta varphi Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split(),
    "αβγδϵζηθικλμνξπρστυϕχψωεϑφΓΔΘΛΞΠΣΥΦΨΩ",
))
IDENTIFIERS = {**GREEK, "infty": "∞", "partial": "∂", "nabla": "∇", "hbar": "ℏ", "ell": "ℓ", "degree": "°", "emptyset": "∅"}
# Greek capitals are set upright.
UPRIGHT_NAMES = {n for n in GREEK if n[0].isupper()}
OPERATORS = {
    "times": "×", "div": "÷", "cdot": "⋅", "pm": "±", "mp": "∓", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥",
    "ll": "≪", "gg": "≫", "ne": "≠", "neq": "≠", "approx": "≈", "equiv": "≡", "sim": "∼", "simeq": "≃",
    "propto": "∝", "to": "→", "rightarrow": "→", "leftarrow": "←", "Rightarrow": "⇒", "Leftrightarrow": "⇔",
    "therefore": "∴", "perp": "⊥", "parallel": "∥", "angle": "∠", "circ": "∘", "bullet": "∙", "prime": "′",
    "in": "∈", "ldots": "…", "dots": "…", "cdots": "⋯", "int": "∫", "oint": "∮", "{": "{", "}": "}",
    "%": "%", "$": "$", "#": "#", "&": "&", "_": "_", "|": "‖",
    "cup": "∪", "cap": "∩", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "mid": "∣", "setminus": "∖",
    "implies": "⟹", "iff": "⟺", "because": "∵",
}
BLACKBOARD = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
# Tables, by environment: what they are called and the bracket each takes on its left and right.
ENVIRONMENTS = {"cases": ("{", ""), "pmatrix": ("(", ")")}
MOST_ROWS, MOST_CELLS = 10, 6
LIMITS = {"sum": "∑", "prod": "∏"}
FUNCTIONS = set("sin cos tan sec csc cot sinh cosh tanh arcsin arccos arctan log ln lg exp min max lim".split())
SPACES = {",": "0.167em", ":": "0.222em", ";": "0.278em", " ": "0.333em", "!": "-0.167em",
          "quad": "1em", "qquad": "2em"}
ACCENTS = {"overrightarrow": "→", "vec": "→", "hat": "^", "bar": "¯", "overline": "¯", "dot": "˙", "ddot": "¨", "tilde": "~"}
FENCES = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "/": "/", ".": "", "\\{": "{", "\\}": "}",
          "\\|": "‖", "\\langle": "⟨", "\\rangle": "⟩", "\\lfloor": "⌊", "\\rfloor": "⌋",
          "\\lceil": "⌈", "\\rceil": "⌉"}
NAMED_FENCES = {name[1:]: mark for name, mark in FENCES.items() if name[1:].isalpha()}
PLAIN = {"+": "+", "-": "−", "=": "=", "<": "<", ">": ">", "/": "/", ",": ",", ".": ".", ";": ";", ":": ":",
         "!": "!", "?": "?", "*": "∗", "'": "′"}


class MathsError(ValueError):
    """Why an expression cannot be shown, in words a creator can act on."""


def _tag(name, content, attributes=""):
    return f"<{name}{attributes}>{content}</{name}>"


def _row(parts):
    return parts[0] if len(parts) == 1 else _tag("mrow", "".join(parts))


def _operator(mark, attributes=""):
    return _tag("mo", escape(mark), attributes)


def _space(width):
    return f'<mspace width="{width}"></mspace>'


class _Parser:
    def __init__(self, source, display):
        self.tokens = _TOKEN.findall(source)
        self.at = 0
        self.display = display

    def peek(self):
        while self.at < len(self.tokens) and self.tokens[self.at].isspace():
            self.at += 1
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self):
        token = self.peek()
        if token is None:
            raise MathsError("it ends too soon")
        self.at += 1
        return token

    def row(self, stop, upright, depth):
        """Items up to the token `stop` (or any of several), which is left in place. None means the end."""
        if depth > MAX_DEPTH:
            raise MathsError("it is nested too deeply")
        stops = stop if isinstance(stop, tuple) else (stop,)
        parts, after_function = [], False
        while (token := self.peek()) not in stops:
            if token is None:
                raise MathsError("a } is missing" if stop == "}" else "an \\end is missing" if isinstance(stop, tuple)
                                 else "a \\right is missing")
            if token in ("&", "\\\\"):
                raise MathsError("& and \\\\ belong only between \\begin and \\end")
            if token in ("}", "\\right", "\\end"):
                raise MathsError(f"there is a {token} with nothing to close")
            if after_function and token not in ("(", "[", "\\left"):
                parts.append(_space("0.167em"))
            # In upright text a run of letters is one name, such as a unit.
            if upright and token.isalpha() and len(token) == 1:
                letters = ""
                while (token := self.peek()) and len(token) == 1 and token.isalpha():
                    letters += self.take()
                    after = self.tokens[self.at] if self.at < len(self.tokens) else ""
                    if after in ("^", "_"):
                        break
                normal = ' mathvariant="normal"' if len(letters) == 1 else ""
                parts.append(self.scripts(_tag("mi", escape(letters), normal), upright, depth))
                after_function = False
                continue
            name = token[1:] if token.startswith("\\") else ""
            base = "<mrow></mrow>" if token in ("^", "_") else self.atom(upright, depth)
            parts.append(self.scripts(base, upright, depth, limits=name in LIMITS or name == "lim"))
            after_function = name in FUNCTIONS
        return parts

    def scripts(self, base, upright, depth, limits=False):
        found = {}
        while self.peek() in ("^", "_"):
            mark = self.take()
            if mark in found:
                raise MathsError(f"there are two {mark} on one symbol")
            found[mark] = self.argument(upright, depth)
        if not found:
            return base
        under = limits and self.display
        if len(found) == 2:
            return _tag("munderover" if under else "msubsup", base + found["_"] + found["^"])
        if "_" in found:
            return _tag("munder" if under else "msub", base + found["_"])
        return _tag("mover" if under else "msup", base + found["^"])

    def argument(self, upright, depth):
        """One group in braces, or a single symbol, as LaTeX reads it."""
        token = self.peek()
        if token is None or token in ("}", "^", "_", "\\right", "&", "\\\\", "\\end"):
            raise MathsError("something is missing after a command, ^ or _")
        if token[0].isdigit() and len(token) > 1:
            # x^12 means x to the 1, then 2.
            self.tokens[self.at : self.at + 1] = [token[0], token[1:]]
        return self.atom(upright, depth)

    def group(self, upright, depth):
        if self.take() != "{":
            raise MathsError("a { is missing")
        parts = self.row("}", upright, depth + 1)
        self.take()
        return _tag("mrow", "".join(parts))

    def fence(self):
        token = self.take()
        if token not in FENCES:
            raise MathsError(f"{token} cannot follow \\left or \\right")
        return _operator(FENCES[token], ' stretchy="true" fence="true"') if FENCES[token] else ""

    def atom(self, upright, depth):
        if depth > MAX_DEPTH:
            raise MathsError("it is nested too deeply")
        if self.peek() == "{":
            return self.group(upright, depth)
        token = self.take()
        if token[0].isdigit():
            return _tag("mn", escape(token))
        if token == "~":
            return _space("0.333em")
        if token.startswith("\\"):
            return self.command(token, upright, depth)
        if token in PLAIN:
            return _operator(PLAIN[token])
        if token in ("(", ")", "[", "]", "|"):
            return _operator(token, ' stretchy="false"')
        if token == "%":
            raise MathsError("write \\% for a per cent sign")
        if token.isalpha() or token == "°":
            return _tag("mi", escape(token), ' mathvariant="normal"' if upright else "")
        if not token.isascii() and token.isprintable():
            return _operator(token)
        raise MathsError(f"{token} is not supported here")

    def environment(self):
        """The name in {name} after \\begin or \\end."""
        if self.take() != "{":
            raise MathsError("a { is missing after \\begin or \\end")
        name = ""
        while (token := self.take()) != "}":
            if not token.isalpha() or len(token) != 1:
                raise MathsError("an environment name is only letters")
            name += token
        return name

    def table(self, upright, depth):
        """\\begin{cases} or \\begin{pmatrix}: rows split by \\\\ and cells by &."""
        kind = self.environment()
        if kind not in ENVIRONMENTS:
            raise MathsError(f"\\begin{{{kind}}} is not supported")
        rows, cells = [], []
        while True:
            parts = self.row(("&", "\\\\", "\\end"), upright, depth + 1)
            token = self.take()
            if token == "\\end" and not parts and not cells:
                break
            cells.append(_tag("mtd", _row(parts) if parts else ""))
            if len(cells) > MOST_CELLS:
                raise MathsError(f"a table may have at most {MOST_CELLS} columns")
            if token == "&":
                continue
            rows.append(_tag("mtr", "".join(cells)))
            cells = []
            if len(rows) > MOST_ROWS:
                raise MathsError(f"a table may have at most {MOST_ROWS} rows")
            if token == "\\end":
                break
        if self.environment() != kind:
            raise MathsError(f"\\end does not match \\begin{{{kind}}}")
        if not rows:
            raise MathsError("the table is empty")
        left, right = ENVIRONMENTS[kind]
        fence = ' stretchy="true" fence="true"'
        grid = _tag("mtable", "".join(rows), ' class="cases"' if kind == "cases" else "")
        return _tag("mrow", (_operator(left, fence) if left else "") + grid + (_operator(right, fence) if right else ""))

    def command(self, token, upright, depth):
        name = token[1:]
        if name.startswith("text") and "{" in name:
            words = re.sub(r"\\([$%&#_{}])", r"\1", token[token.index("{") + 1 : -1])
            # Spaces at the ends would otherwise be dropped by the browser.
            return _tag("mtext", escape(re.sub(r"^ | $", "\u00a0", words)))
        if name in IDENTIFIERS:
            normal = ' mathvariant="normal"' if upright or name in UPRIGHT_NAMES else ""
            return _tag("mi", IDENTIFIERS[name], normal)
        if name in OPERATORS:
            return _operator(OPERATORS[name])
        if name in LIMITS:
            return _operator(LIMITS[name])
        if name in FUNCTIONS:
            return _tag("mi", name)
        if name in NAMED_FENCES:
            return _operator(NAMED_FENCES[name], ' stretchy="false"')
        if name in SPACES:
            return _space(SPACES[name])
        if name in ("frac", "dfrac", "tfrac"):
            fraction = _tag("mfrac", self.argument(upright, depth + 1) + self.argument(upright, depth + 1))
            if name == "frac":
                return fraction
            large = "true" if name == "dfrac" else "false"
            return _tag("mstyle", fraction, f' displaystyle="{large}" scriptlevel="0"')
        if name == "sqrt":
            index = None
            if self.peek() == "[":
                self.take()
                index = _tag("mrow", "".join(self.row("]", upright, depth + 1)))
                self.take()
            body = self.argument(upright, depth + 1)
            return _tag("mroot", body + index) if index else _tag("msqrt", body)
        if name in ("binom", "dbinom", "tbinom"):
            top, bottom = self.argument(upright, depth + 1), self.argument(upright, depth + 1)
            fence = ' stretchy="true" fence="true"'
            return _tag("mrow", _operator("(", fence) + _tag("mfrac", top + bottom, ' linethickness="0"') + _operator(")", fence))
        if name == "mathbb":
            letter = self.take()
            if letter == "{":
                letter, closing = self.take(), self.take()
                if closing != "}":
                    raise MathsError("\\mathbb takes one letter")
            if letter not in BLACKBOARD:
                raise MathsError("\\mathbb is for R, N, Z, Q and C")
            return _tag("mi", BLACKBOARD[letter], ' mathvariant="normal"')
        if name == "begin":
            return self.table(upright, depth)
        if name in ("mathrm", "operatorname"):
            return self.argument(True, depth + 1)
        if name == "mathbf":
            return _tag("mrow", self.argument(True, depth + 1), ' class="bold"')
        if name in ACCENTS:
            wide = "true" if name in ("overline", "overrightarrow") else "false"
            body = self.argument(upright, depth + 1)
            return _tag("mover", body + _operator(ACCENTS[name], f' stretchy="{wide}"'), ' accent="true"')
        if name == "left":
            opening = self.fence()
            parts = self.row("\\right", upright, depth + 1)
            self.take()
            return _tag("mrow", opening + "".join(parts) + self.fence())
        raise MathsError(f"{token} is not supported")


def to_mathml(source, display=False):
    """MathML for one expression, without its dollar signs. Raises MathsError."""
    if len(source) > MAX_CHARS:
        raise MathsError("it is too long")
    # A tab or form feed here is usually a damaged \times or \frac.
    if any(ord(c) < 32 and (c != "\n" or not display) for c in source):
        raise MathsError("it contains a control character")
    parts = _Parser(source, display).row(None, False, 0)
    if not parts:
        raise MathsError("it is empty")
    kind = ' display="block"' if display else ""
    return f"<math{kind}>{_row(parts)}</math>"
