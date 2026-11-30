import io
import logging
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import models
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from docx import Document
from pptx import Presentation

from accounts.models import User
from courses.blocks import add_block
from courses.models import Course, Membership, Objective
from courses.templatetags.richtext import rich
from drafting import jobs, uploads
from drafting.draft import CodeExample, Draft, DraftObjective, Rewrites
from drafting.extraction import ExtractionError, extract
from drafting.models import DraftJob
from drafting.verbatim import Source
from llm import budget, client
from llm.models import LlmCall

CANARY = "zebrafishcanary"
SENTENCE = f"The {CANARY} enzyme binds the promoter region before transcription of the gene can ever begin properly."
MATERIAL = "\n".join([SENTENCE] + [f"Background line {n} about gene regulation and expression in cells." for n in range(12)])
GOOD = Draft(title="Gene control", objectives=[DraftObjective(objective="Explain promoter binding",
                                        notes=["Transcription starts once a protein attaches upstream."], code_examples=[])])


class DraftingTestCase(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        override = override_settings(UPLOAD_DIR=folder.name)
        override.enable()
        self.addCleanup(override.disable)
        make = lambda e: User.objects.create_user(e, name="N", age_confirmed_at=timezone.now())
        self.creator, self.student = make("c@example.org"), make("s@example.org")
        self.course = Course.objects.create(creator=self.creator, title="Genetics")
        self.block = add_block(self.course, "Lecture 1")
        self.client.force_login(self.creator)
        delay = mock.patch("drafting.tasks.draft.delay")
        self.delay = delay.start()
        self.addCleanup(delay.stop)

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, self.block.pk, *args])

    def upload(self, content=MATERIAL.encode(), name="lecture.txt", rights="on"):
        data = {"material": SimpleUploadedFile(name, content)}
        if rights:
            data["rights"] = rights
        return self.client.post(self.url("block_upload"), data)

    def left_over(self):
        return list(self.folder.iterdir())

    def run_job(self, *replies):
        job = DraftJob.objects.first()
        with mock.patch.object(client, "ask", side_effect=list(replies)) as ask:
            jobs.run(job.pk)
        job.refresh_from_db()
        return job, ask

    def stored_text(self):
        values = []
        for model in apps.get_models():
            names = [f.name for f in model._meta.concrete_fields
                     if isinstance(f, (models.CharField, models.TextField, models.JSONField, models.BinaryField))]
            if names:
                values += [str(v) for row in model.objects.values_list(*names) for v in row]
        return " ".join(values)


class UploadTests(DraftingTestCase):
    def test_the_queue_gets_only_the_job_number(self):
        self.upload()
        job = DraftJob.objects.get()
        self.delay.assert_called_once_with(job.pk)
        self.assertEqual([p.name for p in self.left_over()], [f"job-{job.pk}"])
        self.assertNotIn("lecture", self.stored_text().replace("Lecture 1", ""))
        self.assertIsNotNone(job.rights_confirmed_at)

    def test_rights_must_be_confirmed(self):
        self.assertContains(self.upload(rights=None), "confirm your right")
        self.assertFalse(DraftJob.objects.exists())
        self.assertEqual(self.left_over(), [])

    def test_unreadable_types_and_large_files_are_refused(self):
        self.assertContains(self.upload(name="old.doc"), "cannot be read")
        with override_settings(UPLOAD_MAX_BYTES=10):
            self.assertContains(self.upload(), "larger than")
        self.assertFalse(DraftJob.objects.exists())

    def test_django_never_spools_an_upload_to_disk(self):
        with mock.patch("django.core.files.uploadedfile.TemporaryUploadedFile.__init__",
                        side_effect=AssertionError("wrote a temporary file")):
            self.upload(content=b"word " * 800_000, name="big.txt")  # Over Django's usual 2.5 MB.
        self.assertTrue(DraftJob.objects.exists())

    def test_one_draft_per_block_at_a_time(self):
        self.upload()
        self.upload()
        self.assertEqual(DraftJob.objects.count(), 1)

    def test_nothing_is_kept_when_the_budget_is_gone(self):
        LlmCall.objects.create(created_at=timezone.now(), task="draft", model="m", cost_microusd=10**9)
        self.assertContains(self.client.get(self.upload()["Location"]), "budget for this month is used up")
        self.assertFalse(DraftJob.objects.exists())
        self.assertEqual(self.left_over(), [])

    def test_nothing_is_kept_when_the_queue_is_down(self):
        self.delay.side_effect = ConnectionError
        with self.assertLogs("drafting.start", logging.ERROR):
            self.upload()
        self.assertEqual(DraftJob.objects.get().status, "failed")
        self.assertEqual(self.left_over(), [])


class JobTests(DraftingTestCase):
    def test_success_saves_an_unpublished_draft_and_deletes_the_file(self):
        self.block.published_at = timezone.now()
        self.block.save()
        Objective.objects.create(block=self.block, text="Old", notes="Old", position=1)
        self.upload()
        job, ask = self.run_job(GOOD)
        self.assertEqual(job.status, "done")
        self.assertEqual(list(self.block.objectives.values_list("text", flat=True)), ["Explain promoter binding"])
        self.block.refresh_from_db()
        self.assertIsNone(self.block.published_at)
        self.assertEqual(self.left_over(), [])
        self.assertNotIn(CANARY, self.stored_text())
        payer = ask.call_args.kwargs["payer"]
        self.assertEqual((payer.course, payer.creator, payer.student), (self.course, self.creator, None))

    def test_the_file_is_deleted_and_nothing_leaks_however_it_fails(self):
        Objective.objects.create(block=self.block, text="Old", notes="Old", position=1)
        failures = [client.Refused("x"), client.ModelError("x"), client.Unavailable("x"),
                    budget.BudgetExceeded("course"), RuntimeError(f"boom {SENTENCE}")]
        for failure in failures:
            with self.subTest(type(failure).__name__):
                self.upload()
                with self.assertNoLogs(level=logging.CRITICAL), self.assertLogs(level=logging.DEBUG) as logs:
                    logging.getLogger("test").debug("start")
                    job, _ = self.run_job(failure)
                self.assertEqual(job.status, "failed")
                self.assertTrue(job.message)
                self.assertEqual(self.left_over(), [])
                self.assertNotIn(CANARY, " ".join(logs.output))
                self.assertNotIn(CANARY, self.stored_text())
                self.assertEqual(list(self.block.objectives.values_list("text", flat=True)), ["Old"])
                job.delete()

    def test_an_unreadable_file_costs_nothing(self):
        self.upload(content=b"not really a pdf", name="x.pdf")
        job, ask = self.run_job()
        self.assertEqual((job.status, self.left_over()), ("failed", []))
        ask.assert_not_called()

    def test_a_job_runs_only_once(self):
        self.upload()
        self.run_job(GOOD)
        _, ask = self.run_job()
        ask.assert_not_called()

    def test_deleting_the_block_before_the_worker_starts_still_deletes_the_file(self):
        self.upload()
        job_id = DraftJob.objects.get().pk
        self.block.delete()
        jobs.run(job_id)
        self.assertEqual(self.left_over(), [])

    def test_sweep_removes_only_abandoned_files(self):
        uploads.save(1, b"x")
        uploads.sweep()
        self.assertEqual(len(self.left_over()), 1)
        uploads.sweep(now=time.time() + uploads.STALE_SECONDS + 1)
        self.assertEqual(self.left_over(), [])


class CopyingTests(DraftingTestCase):
    def draft_with(self, *notes):
        return Draft(title="Gene control", objectives=[DraftObjective(objective="Explain binding", notes=list(notes), code_examples=[])])

    def test_copied_wording_is_rewritten(self):
        self.upload()
        job, ask = self.run_job(self.draft_with(SENTENCE, "A fine note."), Rewrites(passages=["Said another way."]))
        self.assertEqual(self.block.objectives.get().notes, "Said another way.\n\nA fine note.")
        self.assertNotIn(CANARY, self.stored_text())
        self.assertEqual(ask.call_args_list[1].args, ("rewrite",))

    def test_code_examples_become_fenced_blocks(self):
        self.upload()
        example = CodeExample(language='R"><b', code="```\nfor (i in 1:2) {\n  print(i)\n}\n```")
        self.run_job(Draft(title="Gene control", objectives=[DraftObjective(objective="Loop", notes=["A note."], code_examples=[example])]))
        self.assertEqual(self.block.objectives.get().notes, "A note.\n\n```rb\nfor (i in 1:2) {\n  print(i)\n}\n```")

    def test_wording_still_copied_is_dropped_and_the_creator_told(self):
        self.upload()
        job, _ = self.run_job(self.draft_with(SENTENCE, "A fine note."), Rewrites(passages=[SENTENCE]))
        self.assertEqual(self.block.objectives.get().notes, "A fine note.")
        self.assertIn("Left out 1", job.message)
        self.assertNotIn(CANARY, self.stored_text())

    def test_nothing_copied_survives_a_failed_rewrite(self):
        self.upload()
        job, _ = self.run_job(self.draft_with(SENTENCE), client.ModelError("x"))
        self.assertEqual(job.status, "failed")
        self.assertNotIn(CANARY, self.stored_text())

    def test_what_counts_as_copying(self):
        code = "x <- 1\nfor (i in seq(10)) {\n  total <- total + i\n  print(total)\n}"
        source = Source(SENTENCE + "\n" + code)
        self.assertTrue(source.is_copied_by("Note: " + SENTENCE.upper()))
        self.assertTrue(source.is_copied_by(f"Try:\n```r\n{code}\n```"))
        self.assertFalse(source.is_copied_by("The enzyme binds the promoter region."))
        self.assertFalse(source.is_copied_by("```r\nfor (i in seq(10)) {\n  message(i)\n}\n```"))


def text_pdf(lines):
    """A one-page PDF: (x, font, text) per line, F1 proportional and F2 monospace."""
    body = "".join(f"BT /{font} 10 Tf {x} {780 - 14 * n} Td ({text}) Tj ET\n" for n, (x, font, text) in enumerate(lines))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 6 0 R "
        "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
        f"<< /Length {len(body)} >>\nstream\n{body}endstream",
    ]
    out, offsets = "%PDF-1.4\n", []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{obj}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    return (out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF").encode()


PROSE = [f"This sentence number {n} explains how loops repeat work in a program." for n in range(8)]
CODE = ["for (i in 1:3) {", "  print(i)", "}"]


class ExtractionTests(TestCase):
    def test_pdf_code_keeps_its_indentation(self):
        lines = [(50, "F1", p) for p in PROSE] + [(60, "F2", "for \\(i in 1:3\\) {"), (72, "F2", "print\\(i\\)"), (60, "F2", "}")]
        result = extract(text_pdf(lines), "pdf")
        self.assertIn("```\n" + "\n".join(CODE) + "\n```", result.text)
        self.assertEqual(result.warnings, [])

    def test_pdf_warns_when_code_runs_off_the_page(self):
        lines = [(50, "F1", p) for p in PROSE] + [(60, "F2", "x <- c\\(" + "1, " * 40 + "\\)")]
        self.assertIn("may be cut off", extract(text_pdf(lines), "pdf").warnings[0])

    def test_pdf_warns_when_code_is_clipped_at_the_margin(self):
        # Courier at 10pt is 6pt a character: this ends just past a margin matching the left one.
        lines = [(50, "F1", p) for p in PROSE] + [(60, "F2", "a" * 81)]
        self.assertIn("may be cut off", extract(text_pdf(lines), "pdf").warnings[0])

    def test_docx_code_by_font(self):
        document = Document()
        for line in PROSE:
            document.add_paragraph(line)
        for line in CODE:
            document.add_paragraph().add_run(line).font.name = "Consolas"
        buffer = io.BytesIO()
        document.save(buffer)
        self.assertIn("```\n" + "\n".join(CODE) + "\n```", extract(buffer.getvalue(), "docx").text)

    def test_pptx_code_and_speaker_notes(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = "Loops"
        frame = slide.placeholders[1].text_frame
        frame.text = " ".join(PROSE)
        for line in CODE:
            run = frame.add_paragraph().add_run()
            run.text, run.font.name = line, "Courier New"
        slide.notes_slide.notes_text_frame.text = "Said aloud only."
        buffer = io.BytesIO()
        deck.save(buffer)
        text = extract(buffer.getvalue(), "pptx").text
        self.assertIn("```\n" + "\n".join(CODE) + "\n```", text)
        self.assertIn("Said aloud only.", text)

    def test_markdown_is_passed_through(self):
        source = "\n".join(PROSE) + "\n```r\n" + "\n".join(CODE) + "\n```\n"
        self.assertEqual(extract(source.encode(), "md").text, source)

    def test_refusals(self):
        for data, kind, words in ((b"too short", "txt", "Hardly any"), (b"word " * 30_000, "txt", "too long"),
                                  (b"junk", "docx", "could not be read")):
            with self.assertRaisesMessage(ExtractionError, words):
                extract(data, kind)


class ReviewTests(DraftingTestCase):
    def make_objective(self):
        return Objective.objects.create(block=self.block, text="Use `for` loops", notes="SECRETNOTE", position=1)

    def test_only_the_creator_reaches_material_pages(self):
        objective = self.make_objective()
        self.course.published_at = timezone.now()
        self.course.save()
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.student)
        for url in (self.url("block"), self.url("block_status"), self.url("objective_edit", objective.pk),
                    self.url("objective_delete", objective.pk), self.url("objective_new")):
            self.assertEqual(self.client.get(url).status_code, 404, url)
        for url in (self.url("block_upload"), self.url("block_publish"), self.url("block_unpublish"),
                    self.url("objective_delete", objective.pk)):
            self.assertEqual(self.client.post(url, {"rights": "on"}).status_code, 404, url)
        self.assertTrue(Objective.objects.exists())

    def test_students_see_objectives_only_once_published_and_never_notes(self):
        self.make_objective()
        self.course.published_at = timezone.now()
        self.course.save()
        Membership.objects.create(course=self.course, user=self.student)
        page = reverse("course", args=[self.course.pk])
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(page), "loops")
        self.client.force_login(self.creator)
        self.client.post(self.url("block_publish"))
        self.client.force_login(self.student)
        response = self.client.get(page)
        self.assertContains(response, "Use <code>for</code> loops")
        self.assertNotContains(response, "SECRETNOTE")

    def test_editing_keeps_code_indentation(self):
        self.client.post(self.url("objective_new"), {"text": "T", "notes": "```r\r\nif (x) {\r\n  y\r\n}\r\n```\r\n"})
        self.assertEqual(Objective.objects.get().notes, "```r\nif (x) {\n  y\n}\n```")

    def test_an_empty_block_cannot_be_published(self):
        self.client.post(self.url("block_publish"))
        self.block.refresh_from_db()
        self.assertIsNone(self.block.published_at)
        objective = self.make_objective()
        self.client.post(self.url("block_publish"))
        self.client.post(self.url("objective_delete", objective.pk))
        self.block.refresh_from_db()
        self.assertIsNone(self.block.published_at)

    def test_rendering_never_passes_markup_through(self):
        html = rich('<img src=x onerror=a()> `<b>`\n\n```r" onmouseover="x\ny <- "<script>"\n```\n<script>')
        self.assertNotIn("<img", html)
        self.assertNotIn("<script", html)
        self.assertNotIn('onmouseover="', html)
        self.assertIn("<code>&lt;b&gt;</code>", html)

    def test_code_blocks_render_with_spacing(self):
        html = rich("Look:\n```r\nif (x) {\n  y\n}\n```\nDone.")
        self.assertEqual(html, '<p>Look:</p><pre tabindex="0" role="group" aria-label="r code"><code>if (x) {\n  y\n}</code></pre><p>Done.</p>')
