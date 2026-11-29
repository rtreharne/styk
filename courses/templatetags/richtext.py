"""Show notes and objectives: fenced and inline code only, everything else as plain text.

Text from a model or an upload is escaped before any markup is added.
"""

import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

_FENCE = re.compile(r"^[ \t]*```[ \t]*([\w+-]*)[ \t]*\n(.*?)(?:^[ \t]*```[ \t]*$|\Z)", re.S | re.M)
_INLINE = re.compile(r"`([^`\n]+)`")


def _inline(text):
    return _INLINE.sub(r"<code>\1</code>", str(escape(text)))


def _paragraphs(text):
    return "".join(f"<p>{_inline(p.strip())}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())


@register.filter
def inline_code(text):
    return mark_safe(_inline(text))


@register.filter
def rich(text):
    # split() with two groups gives: text, language, code, text, language, code, ... text
    pieces = _FENCE.split(str(text).replace("\r\n", "\n"))
    html = []
    for index in range(0, len(pieces), 3):
        html.append(_paragraphs(pieces[index]))
        if index + 2 < len(pieces):
            language, code = pieces[index + 1], pieces[index + 2].rstrip("\n")
            label = f"{language} code" if language else "code"
            html.append(f'<pre tabindex="0" role="group" aria-label="{escape(label)}"><code>{escape(code)}</code></pre>')
    return mark_safe("".join(html))
