"""Fill a gap in a student's calculations, in the worker."""

import logging

from django.db.models import F
from django.utils import timezone

from courses.models import Objective
from llm import budget, client
from practice.models import Generation, NumericalTemplate
from practice.numerical import bank
from practice.numerical.kinds import writer_for

log = logging.getLogger(__name__)


def run(objective_id, student_id):
    try:
        objective = Objective.objects.select_related("block__course__creator").get(pk=objective_id)
        # Templates already checked need only their versions, which costs nothing.
        made = [bank.make_versions(item) for item in bank.without_versions(objective)]
        if any(made):
            return _done(objective_id)
        course = objective.block.course
        payer = budget.payer_for(course, course.memberships.get(user_id=student_id).user)
        # Removed ones too, so that a template the creator removed is not written again.
        existing = [t.data for t in NumericalTemplate.objects.filter(objective__block_id=objective.block_id)]
        passed, rejected = writer_for(course).write(objective.text, objective.notes, existing, payer)
        # The creator may have corrected the objective while the model was writing.
        current = Objective.objects.filter(pk=objective_id, text=objective.text, notes=objective.notes)
        if passed and current.exists():
            bank.store(objective, passed)
            return _done(objective_id)
        if not passed and not rejected and not objective.numerical_templates.exists():
            current.update(no_calculation=True)
            # Where the creator insists, wait before asking again.
            return _failed(objective_id) if objective.numerical_needed else _done(objective_id)
        _failed(objective_id)
    except (budget.BudgetExceeded, client.ModelError) as error:
        log.warning("calculations for objective %s not written: %s", objective_id, type(error).__name__)
        _failed(objective_id)
    except Exception as error:
        # Type only: a message could quote course text.
        log.error("calculations for objective %s failed: %s", objective_id, type(error).__name__)
        _failed(objective_id)


def _done(objective_id):
    Generation.objects.filter(objective_id=objective_id, numerical=True).delete()


def _failed(objective_id):
    Generation.objects.filter(objective_id=objective_id, numerical=True).update(
        failed_at=timezone.now(), failures=F("failures") + 1)
