"""The main text of a web page, with code kept as code and maths as LaTeX.

LaTeX the page gives is used as it is; MathML without it is converted (drafting/extraction/mathml.py).
"""

import json
import re
from html.parser import HTMLParser

from drafting.extraction.code import fence
from drafting.extraction.mathml import Converter, Node

# Furniture around the content, and things with no readable text.
SKIP = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form",
        "button", "select", "iframe", "head"}
BREAKS = {"p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr", "br", "blockquote",
          "dt", "dd", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"}
MAIN = {"main", "article"}
# Never closed, so they must not be counted as open.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def _latex(attrs):
    """LaTeX a page carries on the equation itself: Wikipedia's source, or the common alt text."""
    try:
        source = json.loads(attrs.get("data-mw") or "{}")["body"]["extsrc"]
    except (ValueError, KeyError, TypeError):
        source = attrs.get("alttext")
    return " ".join(source.split()) if isinstance(source, str) else ""


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.open = []
        self.everything, self.main, self.line, self.code = [], [], [], []
        self.language = ""
        self.maths = False
        self.equations = Converter()
        self.collecting = []  # MathML being read, outermost first, when the page gave no LaTeX.

    def _inside(self, tags):
        return any(tag in tags for tag, _ in self.open)

    def _put(self, text):
        self.everything.append(text)
        if self._inside(MAIN):
            self.main.append(text)

    def _end_line(self):
        text = " ".join("".join(self.line).split())
        self.line = []
        if text:
            self._put(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.collecting:
            node = Node(tag, attrs)
            self.collecting[-1].children.append(node)
            if tag != "mspace":
                self.collecting.append(node)
            return
        if tag == "math" and not self._inside(SKIP) and not _latex(attrs):
            self.collecting = [Node(tag, attrs)]
            return
        if tag in BREAKS and not self._inside({"pre"}):
            self._end_line()
        if tag == "br" and self._inside({"pre"}):
            self.code.append("\n")
        if tag in VOID:
            return
        if tag == "pre":
            self._end_line()
        found = re.search(r"(?:language|lang)-([\w+-]+)", attrs.get("class") or "")
        if found and (tag == "pre" or self._inside({"pre"})):
            self.language = found.group(1)
        if tag == "math" and not self._inside(SKIP) and (source := _latex(attrs)):
            self.line.append(f" ${source}$ ")
            self.maths = True
            attrs["read"] = True
        read = any(name == "math" and "read" in found for name, found in self.open)
        if tag == "annotation" and "tex" in (attrs.get("encoding") or "") and not read:
            tag, self.maths = "tex", True
        elif tag == "code" and not self._inside({"pre"} | SKIP):
            self.line.append("`")
        self.open.append((tag, attrs))

    def handle_endtag(self, tag):
        if self.collecting:
            names = [node.tag for node in self.collecting]
            if tag in names:
                closed = self.collecting[len(names) - 1 - names[::-1].index(tag):]
                del self.collecting[len(names) - len(closed):]
                if not self.collecting:
                    latex = self.equations.latex(closed[0])
                    self.maths = self.maths or "$" in latex
                    self.line.append(latex)
            return
        if tag == "annotation" and self._inside({"tex"}):
            tag = "tex"
        names = [name for name, _ in self.open]
        if tag not in names:
            return
        if tag in BREAKS and not self._inside({"pre"}):
            self._end_line()
        if tag == "code" and not self._inside({"pre"} | SKIP):
            self.line.append("`")
        if tag == "pre":
            lines = "".join(self.code).strip("\n").split("\n")
            self.code = []
            block = fence(lines)
            if block.startswith("```"):
                block = f"```{self.language}" + block[3:]
            if block:
                self._put(block)
            self.language = ""
        # Closes anything left open inside it too.
        del self.open[len(names) - 1 - names[::-1].index(tag):]

    def handle_data(self, data):
        if self.collecting:
            self.collecting[-1].children.append(data)
            return
        if self._inside(SKIP):
            return
        if self._inside({"tex"}):
            self.line.append(f" ${data.strip()}$ ")
        elif self._inside({"math"}):
            return  # Its LaTeX annotation, if any, says it better than the loose symbols.
        elif self._inside({"pre"}):
            self.code.append(data)
        else:
            self.line.append(data)


def read(data):
    declared = re.search(rb"charset=[\"']?([\w-]+)", data[:4_000], re.I)
    try:
        text = data.decode(declared.group(1).decode() if declared else "utf-8", errors="replace")
    except LookupError:
        text = data.decode("utf-8", errors="replace")
    reader = _Reader()
    reader.feed(text)
    reader.close()
    if reader.collecting:  # A page cut off inside an equation.
        reader.line.append(reader.equations.latex(reader.collecting[0]))
        reader.collecting = []
    reader._end_line()
    main = "\n".join(reader.main)
    # The page's own main part, unless it is too slight to be the content.
    content = main if len(main.split()) >= 200 else "\n".join(reader.everything)
    return content, ["Pictures on the web page were not read.", *reader.equations.warnings()]
