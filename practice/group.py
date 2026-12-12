"""Practising a whole group of blocks as one: its objectives pooled, the least covered first.

Each question still belongs to its own block, so retries, decay, integrity and the spacing of written
answers work as they do in a block. What the group adds is the choice between blocks, and its
figures: mastery over every attempt in the group, coverage over every objective in it.
"""

from datetime import timedelta

from django.utils import timezone

from practice import scoring, selection
from practice.models import Question, Serving

# Kept in the session while a student practises a group, so that Next stays in the group.
SESSION = "practising_group"


def blocks_for(user, course, week, preview):
    """The blocks of a group that can be practised now, in the course's order, each knowing its course."""
    blocks = course.blocks.filter(week=week, locked=False).prefetch_related("objectives").order_by("position", "pk")
    if not preview:
        blocks = blocks.filter(published_at__isnull=False)
    found = []
    for block in blocks:
        if block.objectives.all():
            block.course = course
            found.append(block)
    return found


def open_serving(user, blocks):
    """The question already open in the group, the one opened first if there are several."""
    return (Serving.objects.filter(student=user, block__in=blocks, submitted_at=None, set_aside_at=None)
            .order_by("opened_at", "pk").first())


def choose(user, blocks, now=None):
    """(block, Choice) for the group's next question, or (None, NOTHING).

    Each block proposes its own next question. Between them: one ready before one still to be
    written, a mistake due to come round before anything new, then the objective least covered and
    longest untried. Never the objective just answered, nor a written question after a written one,
    while anything else will do. Ties go to the course's order, never at random.
    """
    now = now or timezone.now()
    never = now - timedelta(days=36_500)
    last = (Serving.objects.filter(student=user, block__in=blocks, submitted_at__isnull=False)
            .select_related("question").order_by("-submitted_at", "-pk").first())
    best = None
    for block in blocks:
        choice, item, retry = selection.proposal(user, block, now)
        if choice.state == selection.NOTHING:
            continue
        written_again = bool(last and last.question.kind == Question.Kind.WAQ and choice.question
                             and choice.question.kind == Question.Kind.WAQ)
        key = (choice.state != selection.READY, not retry,
               bool(last and choice.objective.pk == last.objective_id), written_again,
               round(item.coverage, 2), item.last_attempt or never,
               block.position, block.pk, item.objective.position, item.objective.pk)
        if best is None or key < best[0]:
            best = (key, block, choice)
    if best is None:
        return None, selection.Choice(selection.NOTHING)
    return best[1], best[2]


def pooled(block_scores):
    """One score for several blocks, as though they were one: every attempt, every objective."""
    attempts = sum(score.attempts for score in block_scores)
    correct = sum(round(score.mastery * score.attempts) for score in block_scores)
    objectives = [item for score in block_scores for item in score.objectives]
    return scoring.BlockScore(
        objectives=objectives,
        attempts=attempts,
        mastery=correct / attempts if attempts else 0.0,
        coverage=sum(item.coverage for item in objectives) / len(objectives) if objectives else 0.0,
    )


def standing(user, serving, blocks, now=None):
    """As scoring.standing, for the whole group."""
    now = now or timezone.now()
    now_scores = pooled([scoring.block_score(user, block, now) for block in blocks]).percents
    before = None
    if serving.submitted_at and not Serving.objects.filter(
        student=user, block__in=blocks, submitted_at__gt=serving.submitted_at
    ).exists():
        before = pooled([
            scoring.block_score(user, block, now, without=serving.pk if block.pk == serving.block_id else None)
            for block in blocks
        ]).percents
    return [(label, now_scores[name], None if before is None else now_scores[name] - before[name])
            for label, name in (("Score", "overall"), ("Mastery", "mastery"), ("Coverage", "coverage"))]


def current(request, block):
    """The group being practised, if this block is in it: its number, or None."""
    held = request.session.get(SESSION)
    if held and block.week is not None and held.get("course") == block.course_id and held.get("week") == block.week:
        return block.week
    return None
