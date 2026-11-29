"""Fill a gap in the bank, in the worker."""

import logging

from django.utils import timezone

from courses.models import Objective
from drafting.science import block_is_mathematical
from llm import budget, client
from practice.generate import generate
from practice.models import Generation, Question

log = logging.getLogger(__name__)


def run(objective_id, student_id):
    try:
        objective = Objective.objects.select_related("block__course__creator").get(pk=objective_id)
        course = objective.block.course
        student = course.memberships.get(user_id=student_id).user
        payer = budget.Payer(course=course, creator=course.creator, student=student)
        existing = list(objective.questions.exclude(kind=Question.Kind.NUM).values_list("stem", flat=True))
        written = objective.block.written_on
        how = {"written": written, "maths": block_is_mathematical(objective.block),
               "no_sums": course.calculations}
        made = generate(objective.text, objective.notes, existing, payer, **how)
        if not made:
            made = generate(objective.text, objective.notes, existing, payer, **how)
        # The creator may have corrected the objective while the model was writing.
        current = Objective.objects.filter(pk=objective_id, text=objective.text, notes=objective.notes)
        if made and current.exists():
            Question.objects.bulk_create(Question(objective=objective, **q) for q in made)
            if written and not any(q["kind"] == "waq" for q in made):
                _failed(objective_id)  # So that an old question is not topped up on every visit.
            else:
                Generation.objects.filter(objective_id=objective_id, numerical=False).delete()
        else:
            _failed(objective_id)
    except (budget.BudgetExceeded, client.ModelError) as error:
        log.warning("questions for objective %s not written: %s", objective_id, type(error).__name__)
        _failed(objective_id)
    except Exception as error:
        log.error("questions for objective %s failed: %s", objective_id, type(error).__name__)
        _failed(objective_id)


def _failed(objective_id):
    Generation.objects.filter(objective_id=objective_id, numerical=False).update(failed_at=timezone.now())
