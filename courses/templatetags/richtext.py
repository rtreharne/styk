"""Show course text: fenced and inline code, maths between dollar signs, the rest as plain text.

Text from a model or an upload is escaped before any markup is added.
"""

import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from courses.maths import MathsError, to_mathml

register = template.Library()

_FENCE = re.compile(r"^[ \t]*```[ \t]*([\w+-]*)[ \t]*\n(.*?)(?:^[ \t]*```[ \t]*$|\Z)", re.S | re.M)
_INLINE = re.compile(r"`([^`\n]+)`")
# Whichever starts first wins, so dollars inside code stay code. A single dollar opens maths only
# when text follows it, and closes it only when text precedes it and no digit follows: "$5 and
# $10" is money. \$ is always a dollar sign.
_SPAN = re.compile(
    r"`(?P<code>[^`\n]+)`"
    r"|(?P<dollar>\\\$)"
    r"|\$\$(?P<display>(?:\\.|[^$\\`])+?)\$\$"
    r"|(?<!\$)\$(?!\s)(?P<inline>(?:\\.|[^$\\\n`])+?)(?<!\s)\$(?![\d$])",
    re.S,
)


def _spans(text):
    """Yield (kind, content, source) for plain text, code, dollar signs and maths."""
    last = 0
    for match in _SPAN.finditer(text):
        yield "text", text[last : match.start()], None
        yield match.lastgroup, match[match.lastgroup], match[0]
        last = match.end()
    yield "text", text[last:], None


def _maths(content, display, source):
    try:
        mathml = to_mathml(content, display)
    except MathsError:
        # Shown as typed, escaped. Forms and generation stop this before it is saved.
        return str(escape(source))
    if not display:
        return mathml
    return f'<span class="equation" tabindex="0" role="group" aria-label="equation">{mathml}</span>'


def _inline(text):
    html = []
    for kind, content, source in _spans(str(text)):
        if kind == "code":
            html.append(f"<code>{escape(content)}</code>")
        elif kind == "dollar":
            html.append("$")
        elif kind in ("display", "inline"):
            html.append(_maths(content, kind == "display", source))
        else:
            html.append(str(escape(content)))
    return "".join(html)


def _blocks(text):
    """Yield ("paragraph", text) and ("code", language, code) in order."""
    # split() with two groups gives: text, language, code, text, language, code, ... text
    pieces = _FENCE.split(str(text).replace("\r\n", "\n"))
    for index in range(0, len(pieces), 3):
        for part in re.split(r"\n\s*\n", pieces[index]):
            if part.strip():
                yield "paragraph", part.strip(), None
        if index + 2 < len(pieces):
            yield "code", pieces[index + 2].rstrip("\n"), pieces[index + 1]


def maths_problem(*texts):
    """Why the maths in any of these texts cannot be shown, or None."""
    for text in texts:
        for kind, content, _ in _blocks(text):
            if kind == "code":
                continue
            for span, inner, source in _spans(content):
                if span not in ("display", "inline"):
                    continue
                try:
                    to_mathml(inner, span == "display")
                except MathsError as error:
                    shown = source if len(source) <= 60 else source[:57] + "..."
                    return f"Cannot show the maths {shown}: {error}."
    return None


def has_maths(*texts):
    return any(
        span in ("display", "inline")
        for text in texts
        for kind, content, _ in _blocks(text)
        if kind == "paragraph"
        for span, _, _ in _spans(content)
    )


@register.filter
def inline_code(text):
    """One line of text, with any code and maths."""
    return mark_safe(_inline(text))


@register.filter
def rich(text):
    html = []
    for kind, content, language in _blocks(text):
        if kind == "paragraph":
            html.append(f"<p>{_inline(content)}</p>")
        else:
            label = f"{language} code" if language else "code"
            html.append(f'<pre tabindex="0" role="group" aria-label="{escape(label)}"><code>{escape(content)}</code></pre>')
    return mark_safe("".join(html))
