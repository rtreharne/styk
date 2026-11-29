"""Run one drafting job. The upload is deleted however it ends."""

import logging

from django.db import transaction

from courses.models import Block, Objective
from drafting import uploads
from drafting.draft import draft_block
from drafting.extraction import ExtractionError, extract, pdf
from drafting.models import DraftJob
from drafting.science import looks_mathematical
from llm import budget, client

log = logging.getLogger(__name__)

MESSAGES = {
    "total": "STYK's drafting budget for this month is used up. Try again next month.",
    "course": "This course has used its drafting allowance for this month.",
    "creator": "You have used your drafting allowance for this month.",
}
FAILED = "Drafting did not work. Nothing has changed; please upload the file again."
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


def _run(job):
    course = job.block.course
    try:
        data = uploads.read(job.pk)
        # The text is still needed to check the notes for copied wording.
        extracted = extract(data, job.kind)
        whole = {}
        if job.send_pdf:
            pages = pdf.page_count(data)
            if pages > MOST_PDF_PAGES_SENT:
                return _finish(job.pk, DraftJob.Status.FAILED, TOO_MANY_PAGES)
            whole = {"pdf": data, "pdf_pages": pages}
        result = draft_block(extracted.text, budget.Payer(course=course, creator=course.creator), **whole)
    except ExtractionError as error:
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
    if job.kind == "pdf" and not job.send_pdf and looks_mathematical(extracted.text):
        warnings.append(GARBLED)
    if result.removed:
        warnings.append(f"Left out {result.removed} passage(s) that repeated your file word for word.")
    _replace_objectives(job.block_id, result.objectives)
    _finish(job.pk, DraftJob.Status.DONE, "\n".join(warnings))


@transaction.atomic
def _replace_objectives(block_id, objectives):
    # A new draft is unpublished until the creator has looked at it.
    block = Block.objects.select_for_update().get(pk=block_id)
    block.published_at = None
    block.save(update_fields=["published_at"])
    block.objectives_changed()
    block.objectives.all().delete()
    Objective.objects.bulk_create(
        Objective(block=block, text=text, notes="\n\n".join(notes), position=position)
        for position, (text, notes) in enumerate(objectives, start=1)
    )


def _finish(job_id, status, message):
    DraftJob.objects.filter(pk=job_id).update(status=status, message=message)
