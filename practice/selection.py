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
from practice.models import Generation, NumericalTemplate, Question, Serving
from practice.numerical import bank as templates_bank, mix
from practice.numerical.jobs import MOST_PER_OBJECTIVE as MOST_TEMPLATES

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
    top_up: object = None  # An objective to write for while another question is served.
    numerical: bool = False  # Whether what is to be written is calculations.


def choose(student, block, now=None, skip=None):
    """Decide the next question without creating anything. `skip` leaves out one objective."""
    now = now or timezone.now()
    score = scoring.block_score(student, block, now)
    never = now - timedelta(days=36_500)
    history = list(Serving.objects.filter(student=student, block=block).values_list(
        "question_id", "question__kind", "correct", "opened_at", "question__template_id")
        .order_by("opened_at", "pk"))
    seen = {h[0] for h in history}
    # New numbers in a template already met count as a question already seen.
    seen_templates = {h[4] for h in history if h[4]}
    correct_before = {h[0] for h in history if h[2]}
    correct_templates = {h[4] for h in history if h[2] and h[4]}
    kinds = [h[1] for h in history]
    # Questions since the last written one, or since the start.
    since = next((i for i, kind in enumerate(reversed(kinds)) if kind == Question.Kind.WAQ), None)
    gap = block.course.written_every - 1
    too_soon = since is not None and since < gap
    due = (len(kinds) if since is None else since) >= gap
    objectives = [item.objective for item in score.objectives]
    capable = mix.capable(block, objectives)
    calculation_due = mix.due(kinds, block.numerical_percent)
    templates = Counter(NumericalTemplate.objects.filter(objective__block=block, retired_at=None)
                        .values_list("objective_id", flat=True))
    banks, versions, sizes, with_written = {}, {}, Counter(), set()
    questions = Question.objects.filter(objective__block=block, retired_at=None)
    written_on = block.written_on and _affordable(student, block, now)
    for question in questions:
        if question.kind == Question.Kind.NUM:
            if question.objective_id in capable:
                versions.setdefault(question.objective_id, []).append(question)
            continue
        sizes[question.objective_id] += 1
        if question.kind == Question.Kind.WAQ:
            with_written.add(question.objective_id)
            if too_soon or not written_on:
                continue
        banks.setdefault(question.objective_id, []).append(question)

    def unseen_calculations(objective_id):
        return [v for v in versions.get(objective_id, []) if v.template_id not in seen_templates]

    def priority(item):
        # Lowest coverage, then longest untried. Between equals, one with a question ready,
        # then the creator's order: never at random, or each check could pick a different one.
        has_unseen = (any(q.pk not in seen for q in banks.get(item.objective.pk, []))
                      or bool(unseen_calculations(item.objective.pk)))
        return (round(item.coverage, 2), item.last_attempt or never, not has_unseen,
                item.objective.position, item.objective.pk)

    def pick(unseen):
        # A written one when it is due; otherwise keep the other two kinds roughly level.
        return min(unseen, key=lambda q: (
            (q.kind == Question.Kind.WAQ) != due, kinds.count(q.kind), random.random()))

    for item in sorted(score.objectives, key=priority):
        objective = item.objective
        if objective.pk == skip:
            continue
        bank = banks.get(objective.pk, [])
        unseen = [q for q in bank if q.pk not in seen]
        calculations = versions.get(objective.pk, [])
        written_next = due and any(q.kind == Question.Kind.WAQ for q in unseen)
        if objective.pk in capable and calculation_due and not written_next:
            if new := unseen_calculations(objective.pk):
                return Choice(READY, random.choice(new), objective)
            if item.coverage < REUSE_BELOW:
                again = [v for v in calculations if v.template_id in correct_templates]
                if again:
                    return Choice(READY, _new_numbers(again, history), objective)
            if _may_calculate(student, block, objective, templates[objective.pk], now):
                if unseen:
                    # Something else meanwhile, rather than make the student wait.
                    return Choice(READY, pick(unseen), objective, objective, numerical=True)
                return Choice(WRITING, objective=objective, numerical=True)
            if calculations and not unseen:
                return Choice(READY, _new_numbers(calculations, history), objective)
        if unseen:
            return Choice(READY, pick(unseen), objective)
        if item.coverage < REUSE_BELOW:
            again = [q for q in bank if q.pk in correct_before]
            if again:
                # A bank filled without a written question would otherwise never gain one.
                lacking = (written_on and sizes[objective.pk] < MOST_PER_OBJECTIVE
                           and objective.pk not in with_written)
                top_up = objective if lacking and _may_top_up(objective, now) else None
                return Choice(READY, _longest_ago(again, history), objective, top_up)
        if sizes[objective.pk] < MOST_PER_OBJECTIVE and _may_write(student, block, objective, now):
            return Choice(WRITING, objective=objective)
        if bank:
            return Choice(READY, _longest_ago(bank, history), objective)
        if calculations:
            return Choice(READY, _new_numbers(calculations, history), objective)
    return Choice(NOTHING)


def _new_numbers(versions, history):
    """From the template met longest ago, numbers not seen if there are any left."""
    last = {}
    for _, _, _, opened_at, template_id in history:
        if template_id:
            last[template_id] = max(opened_at, last.get(template_id, opened_at))
    seen = {h[0] for h in history}
    template_id = min({v.template_id for v in versions},
                      key=lambda t: (t in last, last.get(t), t))
    mine = [v for v in versions if v.template_id == template_id]
    unseen = [v for v in mine if v.pk not in seen]
    return random.choice(unseen) if unseen else _longest_ago(mine, history)


def _longest_ago(questions, history):
    last = {}
    for question_id, _, _, opened_at, _ in history:
        last[question_id] = max(opened_at, last.get(question_id, opened_at))
    return min(questions, key=lambda q: last[q.pk])


def _may_calculate(student, block, objective, held, now):
    """Whether calculations for this objective are being, or can be, written."""
    if templates_bank.without_versions(objective).exists():
        return _may_write(student, block, objective, now, numerical=True, free=True)
    return held < MOST_TEMPLATES and _may_write(student, block, objective, now, numerical=True)


def _may_write(student, block, objective, now, numerical=False, free=False):
    generation = Generation.objects.filter(objective=objective, numerical=numerical).first()
    if generation:
        if generation.failed_at:
            # Calculations cost more to write, so a failure waits longer.
            if now - generation.failed_at < (WRITTEN_RETRY_AFTER if numerical else RETRY_AFTER):
                return False
        elif now - generation.started_at < GIVE_UP_AFTER:
            return True  # Someone is already writing: wait for it.
    return free or _affordable(student, block, now)


def _may_top_up(objective, now):
    generation = Generation.objects.filter(objective=objective, numerical=False).first()
    return not (generation and generation.failed_at and now - generation.failed_at < WRITTEN_RETRY_AFTER)


def _affordable(student, block, now):
    course = block.course
    try:
        budget.check(budget.Payer(course=course, creator=course.creator, student=student), 1, now)
    except budget.BudgetExceeded:
        return False
    return True


def request_questions(student, objective, now=None, numerical=False):
    """Queue writing for an objective, unless that is already under way."""
    now = now or timezone.now()
    with transaction.atomic():
        Objective.objects.select_for_update().get(pk=objective.pk)
        mine = {"objective": objective, "numerical": numerical}
        generation = Generation.objects.filter(**mine).first()
        if generation and not generation.failed_at and now - generation.started_at < GIVE_UP_AFTER:
            return
        Generation.objects.update_or_create(**mine, defaults={"started_at": now, "failed_at": None})
    task = tasks.write_numerical if numerical else tasks.write_questions
    try:
        task.delay(objective.pk, student.pk)
    except Exception as error:
        log.error("could not queue questions for objective %s: %s", objective.pk, type(error).__name__)
        Generation.objects.filter(**mine).update(failed_at=now)


def prepare_next(student, block, current_objective_id, now=None):
    """While a question is being answered, write the one likely to be needed after it."""
    following = choose(student, block, now, skip=current_objective_id)
    wanted = following.objective if following.state == WRITING else following.top_up
    if wanted:
        request_questions(student, wanted, now, numerical=following.numerical)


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
