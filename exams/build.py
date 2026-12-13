"""Write an exam's questions, one model request at a time, spread evenly over the objectives."""

import logging
import math
import random
from collections import Counter

from django.db import transaction
from django.utils import timezone

from courses.models import Objective
from drafting.science import block_is_mathematical
from llm import budget, client
from practice.generate import generate
from practice.models import NumericalTemplate, Question
from practice.numerical.formula import Bad
from practice.numerical.kinds import engine_for
from exams.models import Exam, ExamQuestion

log = logging.getLogger(__name__)

SPARE_TRIES = 2
# Tries at drawing a worked question whose wording is not already in the paper.
DRAW_TRIES = 6
SHORT = "Only {have} of {wanted} questions could be written. "
OUT_OF_MONEY = "This month's allowance for writing questions is used up."
GAVE_UP = "You can use these, or ask for the rest again."


def objectives_of(exam):
    return list(Objective.objects.filter(block__course_id=exam.course_id, block_id__in=exam.block_ids)
                .order_by("block__position", "block_id", "position", "pk"))


def _held(exam, objectives):
    """Questions in the paper by block and by objective."""
    block_of = {o.pk: o.block_id for o in objectives}
    by_objective = Counter(exam.questions.values_list("objective_id", flat=True))
    by_block = Counter()
    for objective_id, count in by_objective.items():
        by_block[block_of.get(objective_id)] += count
    return by_block, by_objective


def _next_objective(exam, objectives):
    """From the block with fewest questions, a random one of its least asked objectives.

    So the blocks get equal shares, and a paper with fewer questions than there are objectives
    takes a random spread of them. None when all have had their tries.
    """
    blocks = Counter(o.block_id for o in objectives)

    def tries(o):
        return exam.tries.get(str(o.pk), 0)

    open_ = [o for o in objectives
             if tries(o) < math.ceil(exam.wanted / (len(blocks) * blocks[o.block_id])) + SPARE_TRIES]
    if not open_:
        return None
    by_block, by_objective = _held(exam, objectives)
    fewest = min(by_block[o.block_id] for o in open_)
    block = random.choice(sorted({o.block_id for o in open_ if by_block[o.block_id] == fewest}))
    return min((o for o in open_ if o.block_id == block),
               key=lambda o: (by_objective[o.pk], tries(o), random.random()))


def _drawn(exam, objective):
    """A worked question for this objective with fresh numbers, or None.

    Where the course has calculations on and the objective has worked-question templates (numerical, algebra,
    graph or plot), worked questions and ideas take turns for that objective, as in practice. A worked
    question costs nothing: code draws the numbers and the figure. It is kept only here, never in the
    practice bank.
    """
    if not exam.course.calculations:
        return None
    held = exam.questions.filter(objective=objective)
    if held.filter(drawn=True).count() > held.filter(drawn=False).count():
        return None
    templates = list(NumericalTemplate.objects.filter(objective=objective, retired_at=None))
    seen = set(held.values_list("stem", flat=True))
    for _ in range(DRAW_TRIES):
        if not templates:
            return None
        data = random.choice(templates).data
        engine = engine_for(data)
        try:
            version = engine.draw(data, 1, seed=random.random())[0]
            options = engine.options_for(data, version)
        except (Bad, IndexError):
            continue
        if version["question"] in seen:
            continue
        right = sum(1 for o in options if o["correct"])
        return {"kind": "maq" if right > 1 else "mcq", "stem": version["question"], "drawn": True,
                "figure": version.get("figure"), "explanation": version["solution"],
                "options": [{k: o[k] for k in ("text", "correct", "figure") if o.get(k) is not None} for o in options]}
    return None


def step(exam_id):
    """Make one request. Returns True if there is more to do."""
    exam = Exam.objects.select_related("course__creator").filter(pk=exam_id, status=Exam.Status.WRITING).first()
    if exam is None:
        return False
    have = exam.questions.count()
    objective = _next_objective(exam, objectives_of(exam)) if have < exam.wanted else None
    if objective is None:
        return _finish(exam, GAVE_UP)
    exam.tries[str(objective.pk)] = exam.tries.get(str(objective.pk), 0) + 1
    Exam.objects.filter(pk=exam.pk).update(tries=exam.tries, progressed_at=timezone.now())
    if drawn := _drawn(exam, objective):
        return _keep(exam.pk, objective, [drawn])
    # Practice questions come first: only the latest few are shown to the model, and every one is
    # checked against for repeats.
    existing = [
        *Question.objects.filter(objective=objective).exclude(kind=Question.Kind.NUM).values_list("stem", flat=True),
        *ExamQuestion.objects.filter(objective=objective).values_list("stem", flat=True),
    ]
    course = exam.course
    try:
        made = generate(objective.text, objective.notes, existing,
                        budget.Payer(course=course, creator=course.creator),
                        maths=block_is_mathematical(objective.block))
    except budget.BudgetExceeded:
        return _finish(exam, OUT_OF_MONEY)
    except client.ModelError as error:
        log.warning("exam %s: no questions this time: %s", exam.pk, type(error).__name__)
        made = []
    except Exception as error:
        log.error("exam %s failed: %s", exam.pk, type(error).__name__)
        made = []
    return _keep(exam.pk, objective, made)


@transaction.atomic
def _keep(exam_id, objective, made):
    exam = Exam.objects.select_for_update().filter(pk=exam_id, status=Exam.Status.WRITING).first()
    if exam is None:
        return False
    # A call may bring two. Both are kept only while the block is short of an equal share, so that
    # no block runs ahead of the others by taking pairs.
    objectives = objectives_of(exam)
    blocks = {o.block_id for o in objectives}
    share = exam.wanted // max(len(blocks), 1)
    room = min(exam.wanted - exam.questions.count(),
               max(share - _held(exam, objectives)[0][objective.block_id], 1))
    # The kind there is less of goes in first, which matters when there is room for only one.
    made = sorted((q for q in made if q["kind"] in ExamQuestion.Kind.values),
                  key=lambda q: (exam.questions.filter(kind=q["kind"]).count(), random.random()))
    for question in made[:max(room, 0)]:
        ExamQuestion.objects.create(
            exam=exam, objective=objective, kind=question["kind"], stem=question["stem"],
            # Shuffled once: the model tends to list the right answer first.
            options=random.sample(question["options"], len(question["options"])),
            explanation=question["explanation"], figure=question.get("figure"), drawn=question.get("drawn", False),
        )
    exam.progressed_at = timezone.now()
    exam.save(update_fields=["progressed_at"])
    if exam.questions.count() >= exam.wanted:
        return _finish(exam, "")
    return True


def _finish(exam, reason):
    have = exam.questions.count()
    message = SHORT.format(have=have, wanted=exam.wanted) + reason if have < exam.wanted else ""
    Exam.objects.filter(pk=exam.pk, status=Exam.Status.WRITING).update(
        status=Exam.Status.REVIEW, message=message, progressed_at=timezone.now())
    return False
