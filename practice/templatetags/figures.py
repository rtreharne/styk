import logging

from django import template
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from practice.figures.draw import draw, number
from practice.numerical.formula import Bad

register = template.Library()
log = logging.getLogger(__name__)


@register.simple_tag
def figure(data, uid, option=None):
    """A question's figure, or an option's (`option` is its place in the list): drawn now, from its description.

    The description holds only what can be seen. It is never put in the page: the page gets the
    drawing, its text alternative and a table of values.
    """
    if not data:
        return ""
    try:
        drawn = draw(data, f"{uid}{option or ''}", compact=bool(option),
                     title=f"Graph for option {option}" if option else "Graph for the question")
    except Bad:
        log.error("a figure could not be drawn")
        return mark_safe('<p class="warning">This figure could not be drawn.</p>')
    table = drawn.table
    many = len(table["rows"][0][1]) > 1 if table["rows"] else False
    heads = [f"{table['y']}, curve {i}" for i in range(1, len(table["rows"][0][1]) + 1)] if many else [table["y"]]
    rows = [(number(x), [number(v, 3) if v is not None else "no value" for v in values]) for x, values in table["rows"]]
    return render_to_string("practice/figure.html", {"drawn": drawn, "compact": bool(option), "x": table["x"],
                                                     "heads": heads, "rows": rows})
