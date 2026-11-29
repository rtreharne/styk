"""Which questions have reports the creator has not yet dealt with. Never says who reported."""

from django.db.models import Count

from practice.models import Report


def waiting():
    return Report.objects.filter(dismissed_at=None, question__retired_at=None)


def reported_questions_by_block(course):
    """{block id: number of live questions with a report waiting}."""
    rows = (waiting().filter(question__objective__block__course=course)
            .values_list("question__objective__block").annotate(n=Count("question", distinct=True)))
    return dict(rows)
