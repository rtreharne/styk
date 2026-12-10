"""Importing lecture captions, grouping by week, the licence choice and the way into the lecture."""

import json
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from courses.blocks import add_block, move_block, order_by_week
from courses.models import CLOSED_LICENCE, Course, Membership, Objective
from drafting import captions, jobs, uploads
from drafting.draft import CaptionDraft, CaptionObjective
from drafting.models import CAPTIONS, DraftJob
from drafting.tests import CANARY, DraftingTestCase
from llm import client
from practice.models import Question, Serving

HOST = "https://uni.cloud.panopto.eu/Panopto/Pages/Viewer.aspx?id="
ONE = HOST + "11111111-1111-1111-1111-111111111111"
TWO = HOST + "22222222-2222-2222-2222-222222222222"
THREE = HOST + "33333333-3333-3333-3333-333333333333"


def srt(*cues):
    """Each cue is (seconds, text)."""
    stamp = lambda s: f"{s // 3600:02}:{s // 60 % 60:02}:{s % 60:02},000"
    return "".join(f"{n}\n{stamp(s)} --> {stamp(s + 5)}\n{text}\n\n" for n, (s, text) in enumerate(cues, 1)).encode()


def talk(seconds, word="cells"):
    return srt(*((t, f"the {CANARY} lecture goes on about {word} and membranes {t}") for t in range(0, seconds, 10)))


def index(*rows):
    head = "Week,Lecture,Title,Caption file,Panopto link,Week title\n"
    return (head + "".join(",".join(f'"{v}"' for v in row) + "\n" for row in rows)).encode()


ROWS = [
    (2, 1, "Homeostasis (TG)", "c.srt", THREE, "Control"),
    (1, 1, "Reproduction (BW)", "a.srt", ONE, "Development"),
    (1, 1, "Reproduction (BW)", "b.srt", TWO, "Development"),
    (1, 2, "No recording here", "", "", "Development"),
]
FILES = {"index.csv": index(*ROWS), "a.srt": talk(180), "b.srt": talk(120, "gametes"), "c.srt": talk(120, "glucose"),
         "timestamps.csv": b"anything"}


def drafted(*markers):
    return CaptionDraft(title="ignored", objectives=[
        CaptionObjective(objective=f"Explain idea {n}", notes=["Membranes keep conditions inside a cell steady."],
                         code_examples=[], marker=marker)
        for n, marker in enumerate(markers, 1)])


class ReadingTests(DraftingTestCase):
    def test_rows_make_lectures_with_markers_across_parts(self):
        lectures, left_out = captions.read(FILES)
        self.assertEqual([(x.week, x.title, x.week_title) for x in lectures],
                         [(2, "Lecture 1: Homeostasis", "Control"), (1, "Lecture 1: Reproduction", "Development")])
        both = lectures[1]
        self.assertEqual(both.moments[:2], [[ONE + "&start=0", "part 1, 0:00"], [ONE + "&start=60", "part 1, 1:00"]])
        self.assertEqual(both.moments[3], [TWO + "&start=0", "part 2, 0:00"])
        self.assertEqual(captions.MARKER.findall(both.text), [f"[#{n}]" for n in range(1, 6)])
        self.assertEqual(left_out, ["Week 1, lecture 2: no recording."])

    def test_only_panopto_viewer_links(self):
        for link in ("javascript:alert(1)", "https://evil.example/Panopto/Pages/Viewer.aspx?id=" + ONE[-36:],
                     ONE + '"><script>', "https://uni.panopto.eu.evil.example/Panopto/Pages/Viewer.aspx?id=" + ONE[-36:]):
            files = {"index.csv": index((1, 1, "T", "a.srt", link.replace('"', '""'), "")), "a.srt": talk(120)}
            with self.assertRaises(captions.CaptionError):
                captions.read(files)

    def test_what_cannot_be_read(self):
        for files in ({}, {"index.csv": b"Week,Lecture\n1,1\n"},
                      {"index.csv": index(("one", 1, "T", "a.srt", ONE, ""))},
                      {"index.csv": index((1, 1, "T", "missing.srt", ONE, ""))}):
            with self.assertRaises(captions.CaptionError):
                captions.read(files)


class ImportTests(DraftingTestCase):
    def setUp(self):
        super().setUp()
        self.block.delete()

    def send(self, publish=True, rights=True, files=FILES):
        data = {"files": [SimpleUploadedFile(name, content) for name, content in files.items()]}
        if rights:
            data["rights"] = "on"
        if publish:
            data["publish"] = "on"
        return self.client.post(reverse("import_captions", args=[self.course.pk]), data)

    def run_all(self, *replies):
        queued = DraftJob.objects.filter(status=DraftJob.Status.QUEUED).order_by("pk")
        with mock.patch.object(client, "ask", side_effect=list(replies)) as ask:
            for job in queued:
                jobs.run(job.pk)
        return ask

    def test_a_block_a_lecture_in_week_order(self):
        self.assertRedirects(self.send(), reverse("course", args=[self.course.pk]))
        self.course.refresh_from_db()
        self.assertEqual([(b.week, b.title) for b in self.course.blocks.all()],
                         [(1, "Lecture 1: Reproduction"), (2, "Lecture 1: Homeostasis")])
        self.assertEqual(self.course.week_titles, {"1": "Development", "2": "Control"})
        self.assertTrue(self.course.is_published)
        self.assertEqual([j.kind for j in DraftJob.objects.all()], [CAPTIONS, CAPTIONS])
        self.assertEqual(self.delay.call_count, 2)
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "<h3>Week 1: Development</h3>")
        # Each week starts closed, and says what is inside.
        self.assertContains(page, '<details class="week">', count=2)
        self.assertNotContains(page, '<details class="week" open')
        self.assertContains(page, "1 block · 1 being drafted</span>")
        Membership.objects.get_or_create(course=self.course, user=self.student)
        self.client.force_login(self.student)
        theirs = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(theirs, "<h2>Week 1: Development</h2>")
        self.assertContains(theirs, '<details class="week">', count=2)
        # Coming back from a block opens its week and no other.
        block = self.course.blocks.first()
        back = self.client.get(reverse("course", args=[self.course.pk]), {"block": block.pk})
        self.assertContains(back, '<details class="week" open>', count=1)
        self.assertContains(back, '<details class="week">', count=1)

    def test_drafting_links_each_objective_publishes_and_keeps_no_captions(self):
        self.send()
        # The first job queued is week 2's: markers 2 and 99 (which does not exist).
        ask = self.run_all(drafted(2, 99), drafted(1, 4))
        self.assertIn("[#2]", ask.call_args_list[0].kwargs["user"])
        homeostasis = self.course.blocks.get(week=2)
        self.assertEqual([(o.watch_url, o.watch_label) for o in homeostasis.objectives.all()],
                         [(THREE + "&start=60", "1:00"), ("", "")])
        reproduction = self.course.blocks.get(week=1)
        self.assertEqual(reproduction.objectives.all()[1].watch_url, TWO + "&start=0")
        self.assertEqual(reproduction.objectives.all()[1].watch_label, "part 2, 0:00")
        self.assertTrue(all(b.published_at for b in self.course.blocks.all()))
        # Drafting only: no questions are written.
        self.assertFalse(Question.objects.exists())
        self.assertEqual(self.left_over(), [])
        self.assertNotIn(CANARY, self.stored_text())

    def test_publishing_is_a_choice(self):
        self.send(publish=False)
        self.run_all(drafted(1), drafted(1))
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_published)
        self.assertFalse(any(b.published_at for b in self.course.blocks.all()))

    def test_importing_again_adds_and_retries_only_what_is_missing(self):
        self.send()
        self.run_all(drafted(1), client.ModelError("no"))
        self.send()
        self.assertEqual(self.course.blocks.count(), 2)
        again = DraftJob.objects.filter(status=DraftJob.Status.QUEUED)
        self.assertEqual([j.block.title for j in again], ["Lecture 1: Reproduction"])

    def test_not_while_the_course_is_still_drafting(self):
        self.send()
        self.assertContains(self.send(), "other drafts to finish")
        self.assertEqual(DraftJob.objects.count(), 2)

    def test_queued_captions_outlast_the_usual_sweep(self):
        self.send()
        uploads.sweep(now=timezone.now().timestamp() + 30 * 60)
        self.assertEqual(len(self.left_over()), 2)
        self.assertIn("text", json.loads(uploads.read(DraftJob.objects.first().pk)))
        uploads.sweep(now=timezone.now().timestamp() + 61 * 60)
        self.assertEqual(self.left_over(), [])

    def test_needs_the_rights_tick_and_the_creator(self):
        self.assertContains(self.send(rights=False), "Tick the box")
        self.client.force_login(self.student)
        self.assertEqual(self.send().status_code, 404)
        self.assertFalse(self.course.blocks.exists())


class WeekTests(DraftingTestCase):
    def blocks(self):
        return [b.title for b in self.course.blocks.all()]

    def test_setting_a_week_regroups_and_names_it(self):
        add_block(self.course, "B")
        third = add_block(self.course, "C")
        self.client.post(reverse("block_edit", args=[self.course.pk, third.pk]),
                         {"title": "C", "week": "2", "week_title": "Genes"})
        self.course.refresh_from_db()
        self.assertEqual(self.blocks(), ["C", "Lecture 1", "B"])
        self.assertEqual(self.course.week_titles, {"2": "Genes"})
        self.client.post(reverse("block_edit", args=[self.course.pk, third.pk]), {"title": "C", "week": "2"})
        self.course.refresh_from_db()
        self.assertEqual(self.course.week_titles, {})

    def test_moving_stays_within_the_week(self):
        second = add_block(self.course, "B")
        third = add_block(self.course, "C")
        self.course.blocks.filter(pk__in=[self.block.pk, second.pk]).update(week=1)
        order_by_week(self.course)
        move_block(self.course, third, -1)
        self.assertEqual(self.blocks(), ["Lecture 1", "B", "C"])
        move_block(self.course, second, -1)
        self.assertEqual(self.blocks(), ["B", "Lecture 1", "C"])

    def test_a_course_without_weeks_has_no_week_headings(self):
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertNotContains(page, "<h3>Week")
        self.assertNotContains(page, "Not in a week")


class LicenceTests(DraftingTestCase):
    def settings_form(self, **more):
        return self.client.post(reverse("course_edit", args=[self.course.pk]),
                                {"title": "Genetics", "conceptual_needed": "1", **more})

    def test_a_course_can_keep_all_rights(self):
        self.settings_form(licence=CLOSED_LICENCE)
        self.course.refresh_from_db()
        self.assertEqual(self.course.licence, CLOSED_LICENCE)
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "not openly licensed")
        self.assertContains(page, "with the students of this course")
        self.assertNotContains(page, "creativecommons")
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now())
        self.client.force_login(self.student)
        joined = self.client.get(reverse("join", args=[self.course.share_token]))
        self.assertContains(joined, "All rights reserved")
        self.assertNotContains(joined, "creativecommons")

    def test_open_by_default_and_fixed_while_published(self):
        self.assertTrue(self.course.is_open)
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now())
        self.settings_form(licence=CLOSED_LICENCE)
        self.course.refresh_from_db()
        self.assertTrue(self.course.is_open)


class WatchLinkTests(DraftingTestCase):
    def test_a_question_offers_the_moment_in_the_lecture(self):
        objective = Objective.objects.create(block=self.block, text="Explain", notes="n", position=1,
                                             watch_url=ONE + "&start=760", watch_label="12:40")
        question = Question.objects.create(objective=objective, kind="mcq", stem="Why?", explanation="e",
                                           options=[{"text": "a", "correct": True}, {"text": "b", "correct": False}])
        Membership.objects.create(course=self.course, user=self.student)
        Course.objects.filter(pk=self.course.pk).update(published_at=timezone.now())
        self.block.published_at = timezone.now()
        self.block.save()
        serving = Serving.objects.create(student=self.student, block=self.block, objective=objective,
                                         question=question, opened_at=timezone.now(), option_order=[0, 1])
        self.client.force_login(self.student)
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, f'href="{ONE}&amp;start=760"')
        self.assertContains(page, "Watch this in the lecture · 12:40")
        overview = self.client.get(reverse("practise", args=[self.course.pk, self.block.pk]))
        self.assertContains(overview, "Watch in lecture, 12:40")
        embed = ONE.replace("Viewer.aspx", "Embed.aspx")
        home = reverse("course", args=[self.course.pk])
        for shown in (page, overview):
            self.assertContains(shown, f'href="{home}?block={self.block.pk}#block-{self.block.pk}"')
            self.assertContains(shown, f'data-embed="{embed}&amp;start=760&amp;autoplay=true')
            self.assertContains(shown, "practice/player")
            # Nothing is framed until pressed, and only these pages may frame Panopto.
            self.assertNotContains(shown, "<iframe")
            self.assertIn("frame-src https://*.panopto.eu", shown["Content-Security-Policy"])
            self.assertEqual(shown["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        elsewhere = self.client.get(reverse("course", args=[self.course.pk]))
        # Practise goes straight to a question; the title leads to the block's page.
        self.assertContains(elsewhere, f'action="{reverse("practise_next", args=[self.course.pk, self.block.pk])}"')
        self.assertContains(elsewhere, f'href="{reverse("practise", args=[self.course.pk, self.block.pk])}"')
        self.assertNotIn("frame-src", elsewhere["Content-Security-Policy"])
        self.assertEqual(elsewhere["Cross-Origin-Opener-Policy"], "same-origin")
