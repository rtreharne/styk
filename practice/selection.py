"""Choose what to ask next: lowest coverage first, bank first, generate only to fill a gap.

Where an objective asks for more than one right answer, objectives are interleaved: a second one
is started before returning to the first, and an idea is asked about before a calculation.
"""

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
from practice.models import Generation, NumericalTemplate, Question, Report, Serving
from practice.needs import needs
from practice.numerical import bank as templates_bank
from practice.numerical.jobs import MOST_PER_OBJECTIVE as MOST_TEMPLATES

log = logging.getLogger(__name__)

# A question answered correctly may come round again once coverage has fallen this far.
REUSE_BELOW = 0.9
MOST_PER_OBJECTIVE = 24
# A question got wrong comes round again once this many others have been answered.
RETRY_AFTER_OTHERS = 3
# Wrong this many times running, it stops being brought back as a retry: something else is tried first
# (a calculation's other kinds, an objective's other questions), and it returns by the ordinary choice
# when nothing new is left. Otherwise a flawed or hard question could hold a student for ever.
MISSED_IN_A_ROW = 2
GIVE_UP_AFTER = timedelta(minutes=5)
RETRY_AFTER = timedelta(minutes=2)
# Longer, as there is an old question to serve in the meantime.
WRITTEN_RETRY_AFTER = timedelta(hours=1)
# Calculations are rejected fairly often, so the first few failures are tried again soon.
CALCULATION_RETRY_AFTER = timedelta(minutes=5)
SOON_RETRIES = 3
# Calculations written ahead of the student, this many objectives at a time.
WARM_AT_ONCE = 3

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
    return _Chooser(student, block, now).choose(skip)


def proposal(student, block, now=None):
    """(choice, the objective's score, whether it is a retry): what this block would ask next."""
    now = now or timezone.now()
    chooser = _Chooser(student, block, now)
    retry = chooser._retry(None)
    choice = retry or chooser.choose(None)
    item = next((i for i in chooser.score.objectives if choice.objective and i.objective.pk == choice.objective.pk), None)
    return choice, item, retry is not None


class _Chooser:
    def __init__(self, student, block, now):
        self.student, self.block, self.now = student, block, now
        self.score = scoring.block_score(student, block, now)
        self.history = list(Serving.objects.filter(student=student, block=block).values_list(
            "question_id", "question__kind", "correct", "opened_at", "question__template_id",
            "objective_id", "ineligible", "submitted_at").order_by("opened_at", "pk"))
        self.seen = {h[0] for h in self.history}
        # New numbers in a template already met count as a question already seen.
        self.seen_templates = {h[4] for h in self.history if h[4]}
        self.correct_before = {h[0] for h in self.history if h[2]}
        # Right answers still fresh: asking them again would add nothing.
        self.fresh = {
            h[0] for h in self.history
            if h[2] and not h[6] and h[7]
            and scoring.coverage_at(h[7], now, block.course.half_life_days) >= REUSE_BELOW
        }
        # Written frequency is counted among the conceptual questions.
        self.kinds = [h[1] for h in self.history if h[1] != Question.Kind.NUM]
        since = next((i for i, kind in enumerate(reversed(self.kinds)) if kind == Question.Kind.WAQ), None)
        gap = block.course.written_every - 1
        too_soon = since is not None and since < gap
        self.due = (len(self.kinds) if since is None else since) >= gap
        self.banks, self.versions, self.sizes, self.with_written = {}, {}, Counter(), set()
        self.templates = Counter(NumericalTemplate.objects.filter(objective__block=block, retired_at=None)
                                 .values_list("objective_id", flat=True))
        self.written_on = block.written_on and _affordable(student, block, now)
        for question in Question.objects.filter(objective__block=block, retired_at=None):
            if question.kind == Question.Kind.NUM:
                self.versions.setdefault(question.objective_id, []).append(question)
                continue
            self.sizes[question.objective_id] += 1
            if question.kind == Question.Kind.WAQ:
                self.with_written.add(question.objective_id)
                if too_soon or not self.written_on:
                    continue
            self.banks.setdefault(question.objective_id, []).append(question)

    def ordered(self):
        """Objectives, most wanted first. Never at random, or each check could pick a different one."""
        never = self.now - timedelta(days=36_500)
        interleaving = any(sum(item.tally.need) > 1 for item in self.score.objectives)
        just_asked = self.history[-1][5] if interleaving and self.history else None

        def priority(item):
            # Lowest coverage, then longest untried. Between equals, one with a question ready,
            # then the creator's order.
            pk = item.objective.pk
            has_unseen = (any(q.pk not in self.seen for q in self.banks.get(pk, []))
                          or bool(item.tally.need[1] and self._unseen_versions(pk)))
            # An objective whose idea has just been shown has its calculation next, so that each is
            # asked with its sum soon after; otherwise the one just asked waits behind the others.
            finishing = item.partial and item.last_correct and self._side(item) == "num"
            return (pk == just_asked and not finishing, not finishing, round(item.coverage, 2),
                    item.last_attempt or never, not has_unseen, item.objective.position, pk)

        order = sorted(self.score.objectives, key=priority)
        # With two objectives half done, finish the one waiting longest before starting another.
        # A wrong answer drops out of this, so the student moves on and comes back later.
        started = [item for item in order if item.partial and item.last_correct]
        if len(started) >= 2:
            oldest = min(started, key=lambda item: item.last_attempt)
            order.remove(oldest)
            order.insert(0, oldest)
        return order

    def _retry(self, skip):
        """The oldest mistake that is due to come round again, or None.

        A calculation is its template, so it comes back with other numbers. Never two retries in a
        row, or a few mistakes could keep a student from ever meeting anything new.
        """
        answered = sorted((h for h in self.history if h[7]), key=lambda h: h[7])
        keys = [("template", h[4]) if h[4] else ("question", h[0]) for h in answered]
        if not keys:
            return None
        earlier = [i for i, key in enumerate(keys[:-1]) if key == keys[-1]]
        if earlier and not answered[earlier[-1]][2]:
            return None
        latest = {key: i for i, key in enumerate(keys)}
        missed = Counter()
        for key, attempt in zip(keys, answered):
            missed[key] = 0 if attempt[2] else missed[key] + 1
        due = sorted((i, key) for key, i in latest.items()
                     if not answered[i][2] and len(keys) - 1 - i >= RETRY_AFTER_OTHERS
                     and missed[key] < MISSED_IN_A_ROW)
        if not due:
            return None
        # A student who reported a question is not made to meet it again.
        reported = Report.objects.filter(student=self.student, question__objective__block=self.block)
        gone = {("template", t) if t else ("question", q)
                for q, t in reported.values_list("question_id", "question__template_id")}
        for _, (sort, pk) in due:
            if (sort, pk) in gone:
                continue
            for item in self.score.objectives:
                objective = item.objective
                if objective.pk == skip:
                    continue
                if sort == "template":
                    versions = [v for v in self.versions.get(objective.pk, []) if v.template_id == pk]
                    if versions and item.tally.need[1]:
                        return Choice(READY, _new_numbers(versions, self.history), objective)
                elif item.tally.need[0]:
                    # The banks leave out written questions that are switched off or too soon.
                    for question in self.banks.get(objective.pk, []):
                        if question.pk == pk:
                            return Choice(READY, question, objective)
        return None

    def choose(self, skip):
        if choice := self._retry(skip):
            return choice
        writing, stuck = None, []
        for item in self.ordered():
            if item.objective.pk == skip:
                continue
            if self._side(item) == "num":
                choice = self._calculation(item)
                if choice is None:
                    stuck.append(item)
                    continue
                if choice.state == WRITING:
                    # Rather than wait, ask about something else if anything is ready.
                    writing = writing or choice
                    continue
                return choice
            if choice := self._concept(item):
                return choice
        if writing:
            return writing
        # Calculations that cannot be had just now: keep serving what there is.
        for item in stuck:
            if item.tally.need[0] and (choice := self._concept(item)):
                return choice
            if versions := self.versions.get(item.objective.pk):
                return Choice(READY, _new_numbers(versions, self.history), item.objective)
            if choice := self._concept(item):
                return choice
        # Reaching a spending limit still leaves what is already in the bank.
        for item in self.score.objectives:
            if item.objective.pk != skip and (versions := self.versions.get(item.objective.pk)):
                return Choice(READY, _new_numbers(versions, self.history), item.objective)
        return Choice(NOTHING)

    def _side(self, item):
        """Whether to ask this objective about the idea or for a calculation."""
        conceptual, numerical = item.tally.need
        if not numerical:
            return "concept"
        if not conceptual:
            return "num"
        mine = [h for h in self.history if h[5] == item.objective.pk]
        if not any(h[2] and h[1] != Question.Kind.NUM for h in mine):
            return "concept"
        idea, sum_ = (round(part, 2) for part in item.tally.parts)
        if idea != sum_:
            return "concept" if idea < sum_ else "num"
        return "concept" if mine[-1][1] == Question.Kind.NUM else "num"

    def _unseen_versions(self, objective_id):
        return [v for v in self.versions.get(objective_id, []) if v.template_id not in self.seen_templates]

    def _calculation(self, item):
        """A choice, or None if there is no calculation to be had."""
        objective = item.objective
        versions = self.versions.get(objective.pk, [])
        if new := self._unseen_versions(objective.pk):
            return Choice(READY, random.choice(new), objective)
        # Every kind has been met. One that has faded comes round again with new numbers.
        faded = self.correct_before - self.fresh
        templates = {v.template_id for v in versions if v.pk in faded}
        if templates and item.tally.parts[1] < REUSE_BELOW:
            again = [v for v in versions if v.template_id in templates]
            return Choice(READY, _new_numbers(again, self.history), objective)
        may = _may_calculate(self.student, self.block, objective, self.templates[objective.pk], self.now)
        unmet = [v for v in versions if v.pk not in self.seen]
        if unmet or (versions and not may):
            # New numbers now, while a different kind of question is written for later.
            return Choice(READY, _new_numbers(unmet or versions, self.history), objective,
                          objective if may else None, numerical=True)
        return Choice(WRITING, objective=objective, numerical=True) if may else None

    def _concept(self, item):
        """A choice, or None if there is nothing to ask and nothing can be written."""
        objective = item.objective
        bank = self.banks.get(objective.pk, [])
        unseen = [q for q in bank if q.pk not in self.seen]
        if unseen:
            # A written one when it is due; otherwise keep the other two kinds roughly level.
            question = min(unseen, key=lambda q: (
                (q.kind == Question.Kind.WAQ) != self.due, self.kinds.count(q.kind), random.random()))
            return Choice(READY, question, objective)
        covered = item.tally.parts[0]
        if covered < REUSE_BELOW:
            again = [q for q in bank if q.pk in self.correct_before and q.pk not in self.fresh]
            if again:
                # A bank filled without a written question would otherwise never gain one.
                lacking = (self.written_on and self.sizes[objective.pk] < MOST_PER_OBJECTIVE
                           and objective.pk not in self.with_written)
                top_up = objective if lacking and _may_top_up(objective, self.now) else None
                return Choice(READY, _longest_ago(again, self.history), objective, top_up)
        if self.sizes[objective.pk] < MOST_PER_OBJECTIVE and _may_write(
                self.student, self.block, objective, self.now):
            return Choice(WRITING, objective=objective)
        if bank:
            return Choice(READY, _longest_ago(bank, self.history), objective)
        return None


def _new_numbers(versions, history):
    """From the template met longest ago, numbers not seen if there are any left."""
    last = {}
    for _, _, _, opened_at, template_id, *_ in history:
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
    for question_id, _, _, opened_at, *_ in history:
        last[question_id] = max(opened_at, last.get(question_id, opened_at))
    return min(questions, key=lambda q: last[q.pk])


def _may_calculate(student, block, objective, held, now):
    """Whether calculations for this objective are being, or can be, written."""
    if templates_bank.without_versions(objective).exists():
        return _may_write(student, block, objective, now, numerical=True, free=True)
    return held < MOST_TEMPLATES and _may_write(student, block, objective, now, numerical=True)


def _retry_after(generation, numerical):
    if not numerical:
        return RETRY_AFTER
    # Calculations cost more to write, so after a few failures in a row the wait is longer.
    return CALCULATION_RETRY_AFTER if generation.failures < SOON_RETRIES else WRITTEN_RETRY_AFTER


def _may_write(student, block, objective, now, numerical=False, free=False):
    generation = Generation.objects.filter(objective=objective, numerical=numerical).first()
    if generation:
        if generation.failed_at:
            # Calculations cost more to write, so a failure waits longer.
            if now - generation.failed_at < _retry_after(generation, numerical):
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
        budget.check(budget.payer_for(course, student), 1, now)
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


def warm_calculations(student, block, now=None):
    """Start writing calculations for the objectives likely to be asked soonest, so they are ready.

    Only for objectives with none yet, a few at a time. What cannot be written is not tried again
    sooner than request_questions allows.
    """
    now = now or timezone.now()
    if not block.course.calculations:
        return
    chooser = _Chooser(student, block, now)
    writing = {g.objective_id: g for g in Generation.objects.filter(objective__block=block, numerical=True)}

    def under_way(objective_id):
        g = writing.get(objective_id)
        return bool(g and not g.failed_at and now - g.started_at < GIVE_UP_AFTER)

    room = WARM_AT_ONCE - sum(under_way(pk) for pk in writing)
    for item in chooser.ordered():
        objective = item.objective
        if room <= 0:
            break
        if (not item.tally.need[1] or chooser.versions.get(objective.pk) or chooser.templates[objective.pk]
                or under_way(objective.pk)
                or not _may_write(student, block, objective, now, numerical=True)):
            continue
        request_questions(student, objective, now, numerical=True)
        room -= 1


def prepare_next(student, block, current_objective_id, now=None):
    """While a question is being answered, write what is likely to be needed after it."""
    now = now or timezone.now()
    # The idea comes before the sum, which gives notice to have the sum ready.
    current = block.objectives.get(pk=current_objective_id)
    if needs(block, [current])[current.pk][1] and not Question.objects.filter(
        objective=current, kind=Question.Kind.NUM, retired_at=None
    ).exists():
        held = current.numerical_templates.filter(retired_at=None).count()
        if _may_calculate(student, block, current, held, now):
            request_questions(student, current, now, numerical=True)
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
