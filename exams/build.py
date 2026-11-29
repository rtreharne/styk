"""Write an exam's questions, one model request at a time, spread evenly over the objectives."""

import logging
import math
import random

from django.db import transaction
from django.utils import timezone

from courses.models import Objective
from drafting.science import block_is_mathematical
from llm import budget, client
from practice.generate import generate
from practice.models import Question
from exams.models import Exam, ExamQuestion

log = logging.getLogger(__name__)

SPARE_TRIES = 2
SHORT = "Only {have} of {wanted} questions could be written. "
OUT_OF_MONEY = "This month's allowance for writing questions is used up."
GAVE_UP = "You can use these, or ask for the rest again."


def objectives_of(exam):
    return list(Objective.objects.filter(block__course_id=exam.course_id, block_id__in=exam.block_ids)
                .order_by("block__position", "block_id", "position", "pk"))


def _next_objective(exam, objectives):
    """The one with fewest questions, then fewest tries. None when all have had their tries."""
    have = {}
    for objective_id in exam.questions.values_list("objective_id", flat=True):
        have[objective_id] = have.get(objective_id, 0) + 1
    most_tries = math.ceil(exam.wanted / max(len(objectives), 1)) + SPARE_TRIES
    open_ = [o for o in objectives if exam.tries.get(str(o.pk), 0) < most_tries]
    return min(open_, key=lambda o: (have.get(o.pk, 0), exam.tries.get(str(o.pk), 0)), default=None)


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
    # Practice questions come first: only the latest few are shown to the model, and every one is
    # checked against for repeats.
    existing = [
        *Question.objects.filter(objective=objective).exclude(kind=Question.Kind.NUM).values_list("stem", flat=True),
        *ExamQuestion.objects.filter(objective=objective).values_list("stem", flat=True),
    ]
    course = exam.course
    try:
        made = generate(objective.text, objective.notes, existing,
                        budget.Payer(course=course, creator=course.creator), printable=True,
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
    room = exam.wanted - exam.questions.count()
    # The kind there is less of goes in first, which matters when there is room for only one.
    made = sorted((q for q in made if q["kind"] in ExamQuestion.Kind.values),
                  key=lambda q: (exam.questions.filter(kind=q["kind"]).count(), random.random()))
    for question in made[:max(room, 0)]:
        ExamQuestion.objects.create(
            exam=exam, objective=objective, kind=question["kind"], stem=question["stem"],
            # Shuffled once: the model tends to list the right answer first.
            options=random.sample(question["options"], len(question["options"])),
            explanation=question["explanation"],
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
