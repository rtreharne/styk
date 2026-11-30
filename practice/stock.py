"""Keep enough multiple-choice questions in a block for sprints, written ahead of need.

One model call a step, so that a long fill never holds a worker. The questions join the ordinary
shared bank. The course and its creator pay, not the student whose visit started it.
"""

import logging
from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from courses.models import Block, Objective
from drafting.science import block_is_mathematical
from llm import budget, client
from practice import tasks
from practice.generate import generate
from practice.models import Question, SprintStock

log = logging.getLogger(__name__)

# Multiple-choice questions to hold for a block, and the most that running low may take it to.
RESERVE, MOST = 40, 60
# Calls in a row that add nothing: the material is used up, or something is wrong.
GIVE_UP_AFTER = 6
# Non-numerical questions an objective may hold, as for practice.
MOST_PER_OBJECTIVE = 24
LOST_AFTER = timedelta(minutes=15)
RETRY_AFTER = timedelta(days=1)


def _choice_questions(block):
    return Question.objects.filter(objective__block=block, kind="mcq", retired_at=None)


def request(block, more=0, now=None):
    """Queue writing, unless the block has enough, it is under way or it lately came to nothing.

    `more` asks for that many beyond what there is, for a student who has nearly run through them.
    """
    now = now or timezone.now()
    held = _choice_questions(block).count()
    target = min(max(RESERVE, held + more if more else 0), MOST)
    if held >= target:
        return
    with transaction.atomic():
        Block.objects.select_for_update().get(pk=block.pk)
        stock = SprintStock.objects.filter(block=block).first()
        if stock:
            if stock.failed_at and now - stock.failed_at < RETRY_AFTER:
                return
            if not stock.failed_at and now - stock.progressed_at < LOST_AFTER:
                return
        SprintStock.objects.update_or_create(
            block=block, defaults={"target": target, "misses": 0, "progressed_at": now, "failed_at": None})
    try:
        tasks.fill_stock.delay(block.pk)
    except Exception as error:
        log.error("could not queue sprint questions for block %s: %s", block.pk, type(error).__name__)
        _failed(block.pk)


def _failed(block_id):
    SprintStock.objects.filter(block_id=block_id).update(failed_at=timezone.now())


def step(block_id):
    """Write for the objective that has fewest. True if there is more to do."""
    try:
        stock = SprintStock.objects.select_related("block__course__creator").filter(
            block_id=block_id, failed_at=None).first()
        if not stock:
            return False
        block, course = stock.block, stock.block.course
        if not (block.published_at and course.published_at):
            stock.delete()
            return False
        if _choice_questions(block).count() >= stock.target:
            stock.delete()
            return False
        held = Counter(_choice_questions(block).values_list("objective_id", flat=True))
        others = Counter(Question.objects.filter(objective__block=block, retired_at=None)
                         .exclude(kind=Question.Kind.NUM).values_list("objective_id", flat=True))
        open_to = [o for o in block.objectives.all() if others[o.pk] < MOST_PER_OBJECTIVE]
        if not open_to:
            _failed(block_id)
            return False
        # After a miss, move along, so that one thin objective does not use up the tries.
        ordered = sorted(open_to, key=lambda o: (held[o.pk], o.position, o.pk))
        objective = ordered[stock.misses % len(ordered)]
        existing = list(objective.questions.exclude(kind=Question.Kind.NUM).values_list("stem", flat=True))
        made = generate(objective.text, objective.notes, existing,
                        budget.Payer(course=course, creator=course.creator), choice_only=True,
                        maths=block_is_mathematical(block), no_sums=course.calculations)
        # The creator may have corrected the objective while the model was writing.
        if not Objective.objects.filter(pk=objective.pk, text=objective.text, notes=objective.notes).exists():
            made = []
        Question.objects.bulk_create(Question(objective=objective, **q) for q in made)
        stock.misses = 0 if made else stock.misses + 1
        stock.progressed_at = timezone.now()
        if stock.misses >= GIVE_UP_AFTER:
            stock.failed_at = stock.progressed_at
        stock.save(update_fields=["misses", "progressed_at", "failed_at"])
        return not stock.failed_at
    except (budget.BudgetExceeded, client.ModelError) as error:
        log.warning("sprint questions for block %s not written: %s", block_id, type(error).__name__)
    except Exception as error:
        log.error("sprint questions for block %s failed: %s", block_id, type(error).__name__)
    _failed(block_id)
    return False
