"""Figures: described as data, drawn as SVG by our own code."""

from practice.figures.draw import draw


def check(question):
    """Draw every figure a question carries, so that one that cannot be drawn raises `Bad` before it is kept."""
    if question.figure:
        draw(question.figure)
    for option in question.options:
        if option.get("figure"):
            draw(option["figure"], compact=True)
