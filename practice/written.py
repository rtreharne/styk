"""Checking a written answer as it is typed, and marking it when submitted.

Every judgement is stored against the exact text. The first one stored for a text wins, and
submitting that text reuses it: what was shown as aligned cannot then be marked wrong.
"""

from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from llm import budget, client
from practice import marking
from practice.models import Grade, Serving

MIN_ANSWER_CHARS = 12
MIN_SECONDS_BETWEEN_CHECKS = 3
MOST_CHECKS = 25


class CannotMark(Exception):
    """The service failed or the allowance is gone. Never a judgement on the answer."""


def payer_for(serving):
    course = serving.block.course
    return budget.Payer(course=course, creator=course.creator, student=serving.student)


def _grade(serving, answer):
    digest = marking.fingerprint(answer)
    stored = Grade.objects.filter(serving=serving, fingerprint=digest).first()
    if stored:
        return stored
    try:
        level, aligned = marking.judge(serving.question.stem, serving.question.rubric, answer, payer_for(serving))
    except (client.ModelError, budget.BudgetExceeded) as error:
        raise CannotMark(type(error).__name__) from None
    grade, _ = Grade.objects.get_or_create(
        serving=serving, fingerprint=digest, defaults={"level": level, "aligned": aligned}
    )
    return grade


def check(serving, answer, now=None):
    """The live bar. Returns a dict that says how close, and nothing about why."""
    now = now or timezone.now()
    answer = marking.tidy(answer)
    still_open = Serving.objects.filter(pk=serving.pk, submitted_at=None, set_aside_at=None)
    if not still_open.update(response=answer):
        return {"state": "closed"}
    if len(answer) < MIN_ANSWER_CHARS:
        return {"state": "short"}
    stored = Grade.objects.filter(serving=serving, fingerprint=marking.fingerprint(answer)).first()
    if not stored:
        if serving.checks >= MOST_CHECKS:
            return {"state": "paused"}
        # Claim the slot in one statement, so parallel requests cannot all get through.
        due = Q(last_check_at=None) | Q(last_check_at__lte=now - timedelta(seconds=MIN_SECONDS_BETWEEN_CHECKS))
        if not still_open.filter(due, checks__lt=MOST_CHECKS).update(last_check_at=now, checks=F("checks") + 1):
            return {"state": "wait"}
        try:
            stored = _grade(serving, answer)
        except CannotMark:
            return {"state": "unavailable"}
    return {"state": "aligned" if stored.aligned else "not_yet", "level": stored.level}


def submit(serving, answer, now=None):
    answer = marking.tidy(answer)
    Serving.objects.filter(pk=serving.pk, submitted_at=None).update(response=answer)
    try:
        grade = _grade(serving, answer)
    except CannotMark:
        Serving.objects.filter(pk=serving.pk).update(marking_failed=True)
        raise
    Serving.objects.filter(pk=serving.pk, submitted_at=None, set_aside_at=None).update(
        correct=grade.aligned, submitted_at=now or timezone.now()
    )


def set_aside(serving, now=None):
    """Only after marking has failed, so a student is never stuck. It is not an attempt."""
    return Serving.objects.filter(
        pk=serving.pk, submitted_at=None, set_aside_at=None, marking_failed=True
    ).update(set_aside_at=now or timezone.now())
