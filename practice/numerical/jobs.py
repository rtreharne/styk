"""Write a block's templates, one objective at a time so that no task runs long."""

import logging
from collections import Counter

from django.db import transaction
from django.utils import timezone

from courses.models import Objective
from llm import budget, client
from practice.models import NumericalRun, NumericalTemplate
from practice.numerical import writer

log = logging.getLogger(__name__)

# An objective with this many live templates is left alone.
MOST_PER_OBJECTIVE = 8
OUT_OF_MONEY = "This month's allowance for writing questions is used up."


def step(run_id):
    """Write for the next objective. Returns True if there is more to do."""
    run = (NumericalRun.objects.select_related("block__course__creator")
           .filter(pk=run_id, finished_at=None).first())
    if run is None or not run.waiting:
        return _finish(run) if run else False
    objective_id = run.waiting[0]
    # Taken off first, so that a failure never repeats it for ever.
    NumericalRun.objects.filter(pk=run.pk).update(waiting=run.waiting[1:], progressed_at=timezone.now())
    objective = Objective.objects.filter(pk=objective_id, block_id=run.block_id).first()
    if objective:
        course = run.block.course
        existing = [t.data for t in NumericalTemplate.objects.filter(objective__block_id=run.block_id, retired_at=None)]
        try:
            passed, rejected = writer.write(objective.text, objective.notes, existing,
                                            budget.Payer(course=course, creator=course.creator))
        except budget.BudgetExceeded:
            return _finish(run, OUT_OF_MONEY)
        except client.ModelError as error:
            log.warning("numerical run %s: nothing for an objective: %s", run.pk, type(error).__name__)
            passed, rejected = [], ["the model gave nothing usable for an objective"]
        except Exception as error:
            # Type only: a message could quote course text.
            log.error("numerical run %s failed: %s", run.pk, type(error).__name__)
            passed, rejected = [], ["something went wrong for an objective"]
        _keep(run.pk, objective, passed, rejected)
    run.refresh_from_db()
    return True if run.waiting else _finish(run)


@transaction.atomic
def _keep(run_id, objective, passed, rejected):
    run = NumericalRun.objects.select_for_update().get(pk=run_id)
    # The creator may have corrected the objective while the model was writing.
    if Objective.objects.filter(pk=objective.pk, text=objective.text, notes=objective.notes).exists():
        NumericalTemplate.objects.bulk_create(NumericalTemplate(objective=objective, data=d) for d in passed)
        run.kept += len(passed)
    run.rejected = dict(Counter(run.rejected) + Counter(rejected))
    run.save(update_fields=["kept", "rejected"])


def _finish(run, message=""):
    NumericalRun.objects.filter(pk=run.pk, finished_at=None).update(finished_at=timezone.now(), message=message, waiting=[])
    return False
