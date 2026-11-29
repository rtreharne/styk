from django.core.exceptions import ValidationError

from courses.templatetags.richtext import maths_problem

MATHS_HELP = "Write maths as LaTeX between dollar signs, such as $E = mc^2$, and \\$ for a dollar sign."


def maths(value):
    """Every expression must be one STYK can show."""
    if problem := maths_problem(value):
        raise ValidationError(problem)


def maths_lines(value):
    """For fields where each line is saved as a text of its own."""
    for line in value.splitlines():
        maths(line.strip())
