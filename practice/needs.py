"""How many right answers of each sort an objective asks for: (conceptual, numerical)."""

from drafting.science import block_is_mathematical

MOST = 5


def needs(block, objectives):
    """{objective id: (conceptual, numerical)}. Always at least one in all."""
    course = block.course
    mathematical = None
    found = {}
    for objective in objectives:
        conceptual = objective.conceptual_needed
        conceptual = course.conceptual_needed if conceptual is None else conceptual
        numerical = 0
        if course.calculations:
            numerical = objective.numerical_needed
            if numerical is None:
                if mathematical is None:
                    mathematical = block_is_mathematical(block)
                numerical = course.numerical_needed if mathematical and not objective.no_calculation else 0
        if not conceptual and not numerical:
            conceptual = 1
        found[objective.pk] = (conceptual, numerical)
    return found
