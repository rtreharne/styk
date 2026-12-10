"""Accept an upload and hand it to the worker."""

import json
import logging

from django.db import transaction
from django.utils import timezone

from courses.blocks import add_block, order_by_week
from courses.models import Course
from drafting import tasks, uploads
from drafting.jobs import FAILED, MESSAGES
from drafting.models import CAPTIONS, DraftJob
from llm import budget

log = logging.getLogger(__name__)

MOST_AT_ONCE = 3


class CannotStart(Exception):
    """The message is shown to the creator."""


def _check_budget(course):
    try:
        budget.check(budget.Payer(course=course, creator=course.creator), 1)
    except budget.BudgetExceeded as error:
        raise CannotStart(MESSAGES[error.scope]) from None


def _queue(job, data, queued_long=False):
    try:
        uploads.sweep()
        uploads.save(job.pk, data, queued_long)
        tasks.draft.delay(job.pk)
    except Exception as error:
        uploads.delete(job.pk)
        DraftJob.objects.filter(pk=job.pk).update(status=DraftJob.Status.FAILED, message=FAILED)
        log.error("could not queue draft job %s: %s", job.pk, type(error).__name__)
        raise CannotStart(FAILED) from None


def import_lectures(course, lectures, publish):
    """Make a block for each lecture and queue its drafting. Returns (queued, already there).

    A lecture whose block has objectives is left alone, so importing again adds only what is new
    and retries what failed.
    """
    _check_budget(course)
    waiting, already = [], 0
    with transaction.atomic():
        course = Course.objects.select_for_update().get(pk=course.pk)
        if DraftJob.active().filter(block__course=course).exists():
            raise CannotStart("Wait for this course's other drafts to finish first.")
        for lecture in lectures:
            block = course.blocks.filter(week=lecture.week, title=lecture.title).first()
            if block and block.objectives.exists():
                already += 1
                continue
            if not block:
                block = add_block(course, lecture.title)
                block.week = lecture.week
                block.save(update_fields=["week"])
            if lecture.week_title:
                course.week_titles.setdefault(str(lecture.week), lecture.week_title)
            job = DraftJob.objects.create(block=block, kind=CAPTIONS, publish=publish,
                                          rights_confirmed_at=timezone.now())
            waiting.append((job, lecture))
        course.save(update_fields=["week_titles"])
        order_by_week(course)
    # After the blocks are saved, so that the worker can see them.
    for job, lecture in waiting:
        _queue(job, json.dumps({"text": lecture.text, "moments": lecture.moments}).encode(), queued_long=True)
    return len(waiting), already


def start(block, kind, data, send_pdf=False):
    course = block.course
    _check_budget(course)

    with transaction.atomic():
        Course.objects.select_for_update().get(pk=course.pk)
        active = DraftJob.active()
        if active.filter(block=block).exists():
            raise CannotStart("This block is already being drafted.")
        if active.filter(block__course__creator=course.creator).count() >= MOST_AT_ONCE:
            raise CannotStart("Wait for your other drafts to finish first.")
        job = DraftJob.objects.create(block=block, kind=kind, rights_confirmed_at=timezone.now(),
                                      send_pdf=send_pdf and kind in ("pdf", "url"))

    _queue(job, data)
    return job
