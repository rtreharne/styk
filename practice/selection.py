"""Choose what to ask next: lowest coverage first, bank first, generate only to fill a gap."""

import logging
import random
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from courses.models import Objective
from llm import budget
from practice import scoring, tasks
from practice.models import Generation, Question, Serving

log = logging.getLogger(__name__)

# A question answered correctly may come round again once coverage has fallen this far.
REUSE_BELOW = 0.9
MOST_PER_OBJECTIVE = 24
GIVE_UP_AFTER = timedelta(minutes=5)
RETRY_AFTER = timedelta(minutes=2)
# Longer, as there is an old question to serve in the meantime.
WRITTEN_RETRY_AFTER = timedelta(hours=1)

READY, WRITING, NOTHING = "ready", "writing", "nothing"


@dataclass(frozen=True)
class Choice:
    state: str
    question: object = None
    objective: object = None
    top_up: object = None  # An objective to write for while an old question is served.


def choose(student, block, now=None, skip=None):
    """Decide the next question without creating anything. `skip` leaves out one objective."""
    now = now or timezone.now()
    score = scoring.block_score(student, block, now)
    never = now - timedelta(days=36_500)
    history = list(Serving.objects.filter(student=student, block=block).values_list(
        "question_id", "question__kind", "correct", "opened_at").order_by("opened_at", "pk"))
    seen = {h[0] for h in history}
    kinds = [h[1] for h in history]
    # Questions since the last written one, or since the start.
    since = next((i for i, kind in enumerate(reversed(kinds)) if kind == Question.Kind.WAQ), None)
    gap = block.course.written_every - 1
    too_soon = since is not None and since < gap
    due = (len(kinds) if since is None else since) >= gap
    banks, sizes, with_written = {}, Counter(), set()
    questions = Question.objects.filter(objective__block=block, retired_at=None)
    written_on = block.written_on and _affordable(student, block, now)
    for question in questions:
        sizes[question.objective_id] += 1
        if question.kind == Question.Kind.WAQ:
            with_written.add(question.objective_id)
            if too_soon or not written_on:
                continue
        banks.setdefault(question.objective_id, []).append(question)

    def priority(item):
        # Lowest coverage, then longest untried. Between equals, one with a question ready,
        # then the creator's order: never at random, or each check could pick a different one.
        has_unseen = any(q.pk not in seen for q in banks.get(item.objective.pk, []))
        return (round(item.coverage, 2), item.last_attempt or never, not has_unseen,
                item.objective.position, item.objective.pk)

    for item in sorted(score.objectives, key=priority):
        if item.objective.pk == skip:
            continue
        bank = banks.get(item.objective.pk, [])
        unseen = [q for q in bank if q.pk not in seen]
        if unseen:
            # A written one when it is due; otherwise keep the other two kinds roughly level.
            question = min(unseen, key=lambda q: (
                (q.kind == Question.Kind.WAQ) != due, kinds.count(q.kind), random.random()))
            return Choice(READY, question, item.objective)
        correct_before = {h[0] for h in history if h[2]}
        if item.coverage < REUSE_BELOW:
            again = [q for q in bank if q.pk in correct_before]
            if again:
                # A bank filled without a written question would otherwise never gain one.
                lacking = (written_on and sizes[item.objective.pk] < MOST_PER_OBJECTIVE
                           and item.objective.pk not in with_written)
                top_up = item.objective if lacking and _may_top_up(item.objective, now) else None
                return Choice(READY, _longest_ago(again, history), item.objective, top_up)
        if sizes[item.objective.pk] < MOST_PER_OBJECTIVE and _may_write(student, block, item.objective, now):
            return Choice(WRITING, objective=item.objective)
        if bank:
            return Choice(READY, _longest_ago(bank, history), item.objective)
    return Choice(NOTHING)


def _longest_ago(questions, history):
    last = {}
    for question_id, _, _, opened_at in history:
        last[question_id] = max(opened_at, last.get(question_id, opened_at))
    return min(questions, key=lambda q: last[q.pk])


def _may_write(student, block, objective, now):
    generation = Generation.objects.filter(objective=objective).first()
    if generation:
        if generation.failed_at:
            if now - generation.failed_at < RETRY_AFTER:
                return False
        elif now - generation.started_at < GIVE_UP_AFTER:
            return True  # Someone is already writing: wait for it.
    return _affordable(student, block, now)


def _may_top_up(objective, now):
    generation = Generation.objects.filter(objective=objective).first()
    return not (generation and generation.failed_at and now - generation.failed_at < WRITTEN_RETRY_AFTER)


def _affordable(student, block, now):
    course = block.course
    try:
        budget.check(budget.Payer(course=course, creator=course.creator, student=student), 1, now)
    except budget.BudgetExceeded:
        return False
    return True


def request_questions(student, objective, now=None):
    """Queue writing for an objective, unless that is already under way."""
    now = now or timezone.now()
    with transaction.atomic():
        Objective.objects.select_for_update().get(pk=objective.pk)
        generation = Generation.objects.filter(objective=objective).first()
        if generation and not generation.failed_at and now - generation.started_at < GIVE_UP_AFTER:
            return
        Generation.objects.update_or_create(objective=objective, defaults={"started_at": now, "failed_at": None})
    try:
        tasks.write_questions.delay(objective.pk, student.pk)
    except Exception as error:
        log.error("could not queue questions for objective %s: %s", objective.pk, type(error).__name__)
        Generation.objects.filter(objective=objective).update(failed_at=now)


def prepare_next(student, block, current_objective_id, now=None):
    """While a question is being answered, write the one likely to be needed after it."""
    following = choose(student, block, now, skip=current_objective_id)
    wanted = following.objective if following.state == WRITING else following.top_up
    if wanted:
        request_questions(student, wanted, now)


def serve(student, block, question, now=None):
    """Open a question, or return the one already open: there is never a second."""
    order = list(range(len(question.options or [])))
    random.shuffle(order)
    try:
        with transaction.atomic():
            return Serving.objects.create(
                student=student, block=block, objective_id=question.objective_id, question=question,
                option_order=order, opened_at=now or timezone.now(),
            )
    except IntegrityError:
        return Serving.objects.get(student=student, block=block, submitted_at=None, set_aside_at=None)


def open_serving(student, block):
    return Serving.objects.filter(student=student, block=block, submitted_at=None, set_aside_at=None).first()
