"""Accept an upload and hand it to the worker."""

import logging

from django.db import transaction
from django.utils import timezone

from courses.models import Course
from drafting import tasks, uploads
from drafting.jobs import FAILED, MESSAGES
from drafting.models import LOST_AFTER, DraftJob
from llm import budget

log = logging.getLogger(__name__)

MOST_AT_ONCE = 3


class CannotStart(Exception):
    """The message is shown to the creator."""


def start(block, kind, data, send_pdf=False):
    course = block.course
    try:
        budget.check(budget.Payer(course=course, creator=course.creator), 1)
    except budget.BudgetExceeded as error:
        raise CannotStart(MESSAGES[error.scope]) from None

    with transaction.atomic():
        Course.objects.select_for_update().get(pk=course.pk)
        active = DraftJob.objects.filter(
            status__in=[DraftJob.Status.QUEUED, DraftJob.Status.RUNNING],
            created_at__gt=timezone.now() - LOST_AFTER,
        )
        if active.filter(block=block).exists():
            raise CannotStart("This block is already being drafted.")
        if active.filter(block__course__creator=course.creator).count() >= MOST_AT_ONCE:
            raise CannotStart("Wait for your other drafts to finish first.")
        job = DraftJob.objects.create(block=block, kind=kind, rights_confirmed_at=timezone.now(),
                                      send_pdf=send_pdf and kind in ("pdf", "url"))

    try:
        uploads.sweep()
        uploads.save(job.pk, data)
        tasks.draft.delay(job.pk)
    except Exception as error:
        uploads.delete(job.pk)
        DraftJob.objects.filter(pk=job.pk).update(status=DraftJob.Status.FAILED, message=FAILED)
        log.error("could not queue draft job %s: %s", job.pk, type(error).__name__)
        raise CannotStart(FAILED) from None
    return job
