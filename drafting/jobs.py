"""Run one drafting job. The upload is deleted however it ends."""

import json
import logging

from django.db import transaction
from django.utils import timezone

from courses.models import Block, Objective
from courses.templatetags.richtext import maths_problem
from drafting import fetch, uk_terms, uploads
from drafting.draft import draft_block
from drafting.extraction import ExtractionError, extract, pdf
from drafting.models import CAPTIONS, DraftJob
from drafting.science import looks_mathematical
from llm import budget, client

log = logging.getLogger(__name__)

MESSAGES = {
    "total": "STYK's drafting budget for this month is used up. Try again next month.",
    "course": "This course has used its drafting allowance for this month.",
    "creator": "You have used your drafting allowance for this month.",
}
FAILED = "Drafting did not work. Nothing has changed; please try again."
NOT_PUBLISHED = "Not published: some maths does not display. Correct it, then publish."
# More pages than this would make the prompt long enough for the model's higher price.
MOST_PDF_PAGES_SENT = 20
TOO_MANY_PAGES = f"A whole PDF can be sent only up to {MOST_PDF_PAGES_SENT} pages. Split it, one block per part."
GARBLED = ("This PDF seems to contain maths, which is often garbled in a PDF's text. Check every equation, "
           "or draft again from the Word or PowerPoint file, or tick the option to send the whole PDF.")


def run(job_id):
    uploads.sweep()
    try:
        # Claiming the job in one statement stops a repeated delivery running it twice.
        claimed = DraftJob.objects.filter(pk=job_id, status=DraftJob.Status.QUEUED).update(
            status=DraftJob.Status.RUNNING
        )
        if claimed:
            _run(DraftJob.objects.select_related("block__course__creator").get(pk=job_id))
    except Exception as error:
        # Type only: a message or traceback could quote the upload.
        log.error("draft job %s failed: %s", job_id, type(error).__name__)
        _finish(job_id, DraftJob.Status.FAILED, FAILED)
    finally:
        uploads.delete(job_id)


def _subject(course):
    """An algebra course is A level Mathematics and one marked so is A level Physics: drafting then
    uses UK terms and level."""
    if course.calculation_kind == course.CalculationKind.ALGEBRA:
        return uk_terms.MATHS
    return uk_terms.PHYSICS if course.a_level_physics else None


def _run(job):
    course = job.block.course
    payer = budget.Payer(course=course, creator=course.creator)
    moments = None
    try:
        data, kind = uploads.read(job.pk), job.kind
        if kind == CAPTIONS:
            # Made ready when imported: the marked transcript, and the link for each marker.
            lecture = json.loads(data)
            moments = lecture["moments"]
            result = draft_block(lecture["text"], payer, captions=True, subject=_subject(course))
            return _done(job, result, [], moments)
        if kind == "url":
            # What waits in the memory-only folder is the address; the page is only ever held in memory.
            data, kind = fetch.fetch(data.decode())
        send_pdf = job.send_pdf and kind == "pdf"
        # The text is still needed to check the notes for copied wording.
        extracted = extract(data, kind)
        whole = {}
        if send_pdf:
            pages = pdf.page_count(data)
            if pages > MOST_PDF_PAGES_SENT:
                return _finish(job.pk, DraftJob.Status.FAILED, TOO_MANY_PAGES)
            whole = {"pdf": data, "pdf_pages": pages}
        result = draft_block(extracted.text, payer, subject=_subject(course), **whole)
    except (ExtractionError, fetch.FetchError) as error:
        return _finish(job.pk, DraftJob.Status.FAILED, str(error))
    except budget.BudgetExceeded as error:
        return _finish(job.pk, DraftJob.Status.FAILED, MESSAGES.get(error.scope, FAILED))
    except client.Refused:
        return _finish(job.pk, DraftJob.Status.FAILED,
                       "The model would not draft from this material. You can write the objectives yourself.")
    except client.ModelError:
        return _finish(job.pk, DraftJob.Status.FAILED, FAILED)
    except FileNotFoundError:
        return _finish(job.pk, DraftJob.Status.FAILED, FAILED)

    warnings = list(extracted.warnings)
    if kind == "pdf" and not send_pdf and looks_mathematical(extracted.text):
        warnings.append(GARBLED)
    _done(job, result, warnings, title=extracted.title or result.title)


def _done(job, result, warnings, moments=None, title=""):
    if result.removed:
        warnings.append(f"Left out {result.removed} passage(s) that repeated your material word for word.")
    if result.unshown:
        warnings.append(f"Left out {result.unshown} passage(s) whose maths could not be written so that STYK can "
                        "show it. Check the notes for gaps.")
    if result.unfit:
        warnings.append(f"Left out {result.unfit} passage(s) beyond A level, or in American wording "
                        "that could not be put into UK terms. Check the notes for gaps.")
    links = [moments[n - 1] if moments and 0 < n <= len(moments) else ("", "")
             for n in (result.markers if moments else [0] * len(result.objectives))]
    publish = job.publish
    if publish and any(maths_problem(text, "\n\n".join(notes)) for text, notes in result.objectives):
        publish = False
        warnings.append(NOT_PUBLISHED)
    _replace_objectives(job.block_id, result.objectives, title, links, publish)
    _finish(job.pk, DraftJob.Status.DONE, "\n".join(warnings))


@transaction.atomic
def _replace_objectives(block_id, objectives, title, links, publish):
    # A new draft is unpublished until the creator has looked at it, unless they chose otherwise.
    block = Block.objects.select_for_update().get(pk=block_id)
    block.published_at = timezone.now() if publish else None
    # Only a block the creator left unnamed is named for them.
    if block.untitled and title:
        block.title, block.untitled = title, False
    block.save(update_fields=["published_at", "title", "untitled"])
    block.objectives_changed()
    block.objectives.all().delete()
    Objective.objects.bulk_create(
        Objective(block=block, text=text, notes="\n\n".join(notes), position=position,
                  watch_url=url, watch_label=label)
        for position, ((text, notes), (url, label)) in enumerate(zip(objectives, links), start=1)
    )


def _finish(job_id, status, message):
    DraftJob.objects.filter(pk=job_id).update(status=status, message=message)
