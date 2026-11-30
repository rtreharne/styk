"""A sprint: against the clock, three lives, only questions already got right in practice.

The server keeps the time and does the marking. Nothing here counts towards mastery or coverage.
"""

import random
from datetime import timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from practice.models import Question, Report, Serving, SprintItem, SprintName, SprintRun
from practice.names import name_for

LIVES = 3
# A right answer is worth this, and up to as much again for the share of the time left.
POINTS = 100
BOARD = 10
# Questions got right in practice before a sprint is offered.
NEEDED = 10
# Seconds allowed: an exponential fall from FIRST towards LAST, a quarter of the way left for each
# right answer.
FIRST, LAST, KEPT = 60, 15, 0.75
# For the time a submission spends on its way.
GRACE = timedelta(seconds=2)


def allowed(right):
    return round(LAST + (FIRST - LAST) * KEPT ** right)


def pool(student, block):
    """Multiple-choice questions whose latest practice answer was right, still in use and not reported.

    One got wrong is left for practice to bring back: a sprint does not ask it.
    """
    latest = dict(
        Serving.objects.filter(student=student, block=block, submitted_at__isnull=False)
        .order_by("submitted_at", "pk").values_list("question_id", "correct")
    )
    return Question.objects.filter(
        pk__in=[pk for pk, correct in latest.items() if correct],
        retired_at=None, objective__block=block, kind="mcq",
    ).exclude(pk__in=Report.objects.filter(student=student).values("question_id"))


def best(student, block):
    """The most points in one run, or None before the first."""
    return SprintRun.objects.filter(student=student, block=block).aggregate(best=Max("points"))["best"]


def worth(item, now):
    left = (deadline(item) - now).total_seconds()
    return POINTS + round(POINTS * min(max(left / item.seconds, 0), 1))


def scoreboard(student, block):
    """Best run of each current member, under their three words. The reader's own row is always shown."""
    ranked = list(
        SprintRun.objects.filter(block=block, points__gt=0, student__memberships__course=block.course_id)
        .values("student").annotate(best=Max("points")).order_by("-best", "student")
    )
    names = dict(SprintName.objects.filter(student__in=[row["student"] for row in ranked])
                 .values_list("student_id", "name"))
    rows = [{"place": place, "name": names.get(row["student"], ""), "points": row["best"],
             "you": row["student"] == student.pk} for place, row in enumerate(ranked, 1)]
    return rows[:BOARD] + [row for row in rows[BOARD:] if row["you"]]


def current(student, block):
    return SprintRun.objects.filter(student=student, block=block, ended_at=None).order_by("-pk").first()


def deadline(item):
    return item.asked_at + timedelta(seconds=item.seconds)


def _locked(run):
    return SprintRun.objects.select_for_update().get(pk=run.pk)


def _serve(run, now):
    """The next question, or the end of the run when there is none left."""
    asked = run.items.values("question_id")
    left = list(pool(run.student, run.block).exclude(pk__in=asked))
    if not left:
        run.ended_at = now
        run.save(update_fields=["ended_at"])
        return
    question = random.choice(left)
    order = list(range(len(question.options)))
    random.shuffle(order)
    SprintItem.objects.create(run=run, question=question, option_order=order, seconds=allowed(run.right), asked_at=now)


@transaction.atomic
def start(student, block, now=None):
    now = now or timezone.now()
    # Locking the student's earlier runs stops a double click starting two.
    running = SprintRun.objects.select_for_update().filter(student=student, block=block, ended_at=None).first()
    if running:
        return running
    if pool(student, block).count() < NEEDED:
        return None
    name_for(student)
    run = SprintRun.objects.create(student=student, block=block, started_at=now)
    _serve(run, now)
    return run


def _mark(run, item, chosen, correct, timed_out, now):
    item.chosen, item.correct, item.timed_out, item.submitted_at = chosen, correct, timed_out, now
    item.points = worth(item, now) if correct else 0
    item.save(update_fields=["chosen", "correct", "timed_out", "submitted_at", "points"])
    if correct:
        run.right += 1
        run.points += item.points
    else:
        run.wrong += 1
        if run.wrong >= LIVES:
            run.ended_at = now
    run.save(update_fields=["right", "points", "wrong", "ended_at"])
    # Straight on, with no feedback in between.
    if not run.ended_at:
        _serve(run, now)


@transaction.atomic
def answer(run, item_pk, positions, now=None):
    """`positions` are the places, as shown, of the chosen options. False if nothing was chosen in time."""
    now = now or timezone.now()
    run = _locked(run)
    item = run.items.select_related("question").filter(pk=item_pk, submitted_at=None).first()
    if run.ended_at or item is None:
        return True  # Already dealt with: a second submission changes nothing.
    places = {int(p) for p in positions if str(p).isdigit() and int(p) < len(item.option_order)}
    if now > deadline(item) + GRACE:
        _mark(run, item, [], False, True, now)
    elif not places:
        # The page sends nothing chosen when its clock runs out.
        if now < deadline(item) - GRACE:
            return False
        _mark(run, item, [], False, True, now)
    else:
        chosen = sorted(item.option_order[p] for p in places)
        right = [i for i, option in enumerate(item.question.options) if option["correct"]]
        _mark(run, item, chosen, chosen == right, False, now)
    return True


@transaction.atomic
def expire(run, now=None):
    """A question left past its time is lost, however the page was closed or reloaded."""
    now = now or timezone.now()
    run = _locked(run)
    item = run.items.filter(submitted_at=None).first()
    if item and not run.ended_at and now > deadline(item) + GRACE:
        _mark(run, item, [], False, True, now)
