"""Which engine and which writer a calculation belongs to: numerical (physics), algebra, or a graph."""

from practice.algebra import template as algebra_template
from practice.algebra import writer as algebra_writer
from practice.graphs import template as graph_template
from practice.numerical import template as numerical_template
from practice.numerical import writer as numerical_writer


def is_algebra(data):
    return data.get("engine") == "algebra"


def is_graph(data):
    return data.get("engine") == "graph"


def engine_for(data):
    """The module that draws filled-in versions of this template."""
    if is_graph(data):
        return graph_template
    return algebra_template if is_algebra(data) else numerical_template


def writer_for(course):
    """The module that writes new templates for this course."""
    return algebra_writer if course.calculation_kind == course.CalculationKind.ALGEBRA else numerical_writer
