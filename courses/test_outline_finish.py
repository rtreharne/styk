from unittest import mock

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from courses import outline_finish as finish
from courses.models import Course, Objective
from drafting import uk_terms
from drafting.models import DraftJob
from practice.models import NumericalTemplate


class FinishTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner@example.org", name="O", age_confirmed_at=timezone.now())
        self.course = Course.objects.create(creator=self.user, title="Physics", group_word="Module")
        self.written = []

    def block(self, title, objectives, week=3):
        block = self.course.blocks.create(title=title, week=week, position=len(self.written) + 1)
        for position, text in enumerate(objectives, start=1):
            Objective.objects.create(block=block, text=text, notes="Notes about it.", position=position)
        return block

    def write(self, block, say):
        self.written.append(block.title)
        return True

    def run_it(self, blocks, publish=True, subject=uk_terms.PHYSICS, write=None):
        return finish.finish(self.course, blocks, publish=publish, wait=lambda: None, say=lambda t: None,
                             subject=subject, write=write or self.write)

    GOOD = ["Define displacement and say it is a vector.", "Calculate average velocity from a displacement and time.",
            "Explain why speed and velocity differ.", "Interpret a displacement-time graph."]

    def test_a_block_that_passes_is_published_after_its_questions_are_written(self):
        block = self.block("Good", self.GOOD)
        digest = self.run_it([block])
        block.refresh_from_db()
        self.assertIsNotNone(block.published_at)
        self.assertEqual(self.written, ["Good"])
        self.assertIn("PUBLISHED", digest[0])

    def test_nothing_is_published_without_the_flag(self):
        block = self.block("Good", self.GOOD)
        self.run_it([block], publish=False)
        block.refresh_from_db()
        self.assertIsNone(block.published_at)

    def test_a_block_with_too_few_objectives_or_american_wording_is_left_unpublished_and_named(self):
        thin = self.block("Thin", self.GOOD[:2])
        american = self.block("American", self.GOOD[:3] + ["Find the net force on the box."])
        digest = self.run_it([thin, american])
        for block in (thin, american):
            block.refresh_from_db()
            self.assertIsNone(block.published_at)
        self.assertIn("only 2 objective(s)", digest[0])
        self.assertIn("net force", digest[1])

    def test_a_block_that_was_not_drafted_is_reported(self):
        block = self.course.blocks.create(title="Empty", week=3, position=1)
        DraftJob.objects.create(block=block, kind="url", status="failed", message="It did not work.",
                                rights_confirmed_at=timezone.now())
        digest = self.run_it([block])
        self.assertIn("NOT DRAFTED. It did not work.", digest[0])

    def test_objectives_that_repeat_another_block_are_noted_not_blocking(self):
        self.block("First", ["Distinguish between displacement and distance travelled for a journey.",
                             *self.GOOD[1:]])
        second = self.block("Second", ["Distinguish distance travelled from displacement for a journey.",
                                       "Define acceleration.", "Calculate acceleration from a velocity change."])
        digest = self.run_it([second])
        second.refresh_from_db()
        self.assertIsNotNone(second.published_at)
        self.assertIn("overlaps First", digest[0])

    def test_it_stops_writing_when_the_allowance_runs_out_and_says_so(self):
        first = self.block("One", self.GOOD)
        second = self.block("Two", self.GOOD)
        digest = self.run_it([first, second], write=lambda block, say: self.written.append(block.title) or False)
        self.assertEqual(self.written, ["One"])
        self.assertIn("allowance", digest[-1])

    def test_a_published_block_stays_published_and_unwritten_objectives_are_noted(self):
        block = self.block("Done", self.GOOD)
        block.published_at = timezone.now()
        block.save()
        digest = self.run_it([block])
        self.assertIn("already published", digest[0])
        self.assertNotIn("no worked questions", digest[0])
        self.course.calculations = True
        self.course.save()
        block.objectives.update(numerical_needed=1)
        self.assertIn("no worked questions were kept", self.run_it([block])[0])

    def test_only_objectives_that_need_a_calculation_and_have_no_templates_are_written_for(self):
        self.course.calculations = True
        self.course.save()
        block = self.block("Partly", self.GOOD)
        block.objectives.update(numerical_needed=1)
        last = block.objectives.last()
        last.numerical_needed = 0
        last.save()
        first = block.objectives.first()
        NumericalTemplate.objects.create(objective=first, data={}, retired_at=timezone.now())
        with mock.patch.object(finish.jobs, "step", return_value=False) as step:
            with mock.patch.object(finish.NumericalRun.objects, "create") as create:
                create.return_value = mock.Mock(pk=1, kept=0, rejected={}, message="")
                create.return_value.refresh_from_db = lambda: None
                finish.write_questions(block, say=lambda t: None)
        waiting = create.call_args.kwargs["waiting"]
        self.assertEqual(len(waiting), 2)
        self.assertNotIn(first.pk, waiting)
        self.assertNotIn(last.pk, waiting)
