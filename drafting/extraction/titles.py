"""The title a document plainly gives itself. Empty where that would be a guess.

Only marked-up titles count. PDF and plain text have none to rely on, so drafting reads those.
The file's name is never used: STYK does not keep it.
"""

import io
import re
from html.parser import HTMLParser

from docx import Document
from pptx import Presentation

MAX_CHARS = 120
# What software and sites call things nobody has named.
GENERIC = {"untitled", "home", "document", "presentation", "powerpoint presentation", "title", "welcome",
           "index", "contents", "slide 1"}


def tidy(text):
    text = " ".join(re.sub(r"[`$¶]", "", text or "").split())
    # Section numbering such as "4." or "2.1" belongs to the site, not the title.
    text = re.sub(r"^\d+(\.\d+)*[.)]\s+|^\d+(\.\d+)+\s+", "", text)
    if len(text) < 3 or len(text) > MAX_CHARS or text.lower() in GENERIC:
        return ""
    return text


class _Headings(HTMLParser):
    """The first main heading, and the browser tab's title."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found = {"h1": [], "title": []}
        self.inside, self.done, self.skip = None, set(), 0

    def handle_starttag(self, tag, attrs):
        if tag in ("svg", "script", "style"):
            self.skip += 1
        elif tag in self.found and tag not in self.done:
            self.inside = tag

    def handle_endtag(self, tag):
        if tag in ("svg", "script", "style"):
            self.skip = max(self.skip - 1, 0)
        elif tag == self.inside:
            self.done.add(tag)
            self.inside = None

    def handle_data(self, data):
        if self.inside and not self.skip:
            self.found[self.inside].append(data)


def _html(data):
    reader = _Headings()
    reader.feed(data.decode("utf-8", errors="replace"))
    heading = tidy("".join(reader.found["h1"]))
    if heading:
        return heading
    # A tab title usually ends with the site's name.
    return tidy(re.split(r"\s+[|·–—-]\s+", "".join(reader.found["title"]).strip())[0])


def _markdown(data):
    text = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S).lstrip()
    # Only a heading that opens the document.
    found = re.match(r"#[ \t]+(.+?)[ \t#]*(\n|\Z)", text)
    return tidy(re.sub(r"(?<!\w)(\*{1,2}|_{1,2})(\S(?:.*?\S)?)\1(?!\w)", r"\2", found.group(1))) if found else ""


def _docx(data):
    written = [p for p in Document(io.BytesIO(data)).paragraphs if p.text.strip()]
    for paragraph in written[:10]:
        if paragraph.style.name == "Title":
            return tidy(paragraph.text)
    return tidy(written[0].text) if written and written[0].style.name == "Heading 1" else ""


def _pptx(data):
    slides = Presentation(io.BytesIO(data)).slides
    title = slides[0].shapes.title if len(slides) else None
    return tidy(title.text) if title is not None else ""


FINDERS = {"html": _html, "md": _markdown, "docx": _docx, "pptx": _pptx}


def find(data, kind):
    try:
        return FINDERS[kind](data) if kind in FINDERS else ""
    except Exception:
        # A missing title is never a reason to fail, and the error could quote the material.
        return ""
