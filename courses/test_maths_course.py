from unittest import mock

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from courses import maths_outline as outline
from courses.management.commands.build_maths_course import build
from courses.models import Course, Objective
from drafting import jobs
from drafting.draft import Draft, DraftObjective
from drafting.models import DraftJob
from drafting.tests import DraftingTestCase
from llm import client
from llm.style import UK_MATHS


def total():
    return sum(len(sections) for _, _, sections in outline.MODULES)


class CourseBuilderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner@example.org", name="O", age_confirmed_at=timezone.now())
        patch = mock.patch("courses.management.commands.build_maths_course.start.start")
        self.start = patch.start()
        self.addCleanup(patch.stop)

    def build(self, modules=(1, 2, 3)):
        return build(self.user, set(modules), wait=lambda: None, say=lambda text: None)

    def test_the_course_is_an_algebra_course_in_modules_and_not_published(self):
        course, queued = self.build()
        self.assertEqual(queued, total())
        self.assertEqual((course.group_word, course.calculations, course.calculation_kind),
                         ("Module", True, Course.CalculationKind.ALGEBRA))
        self.assertTrue(course.is_open)
        self.assertFalse(course.is_published)
        self.assertEqual(course.week_titles, {"1": "Algebra and functions", "2": "Differentiation",
                                                "3": "Coordinate geometry in the (x, y) plane"})
        self.assertIn("CC BY-NC-SA 4.0", course.description)
        self.assertIn("not endorsed", course.description)

    def test_each_block_is_in_its_module_in_order_and_drafted_from_its_address(self):
        course, _ = self.build()
        blocks = list(course.blocks.all())
        self.assertEqual([b.week for b in blocks], sorted(b.week for b in blocks))
        self.assertEqual(len(blocks), total())
        sent = [(call.args[0].title, call.args[2].decode()) for call in self.start.call_args_list]
        self.assertEqual(sorted(sent), sorted((t, a) for _, _, s in outline.MODULES for t, a in s))
        self.assertTrue(all(call.args[1] == "url" for call in self.start.call_args_list))

    def test_a_module_can_be_built_alone(self):
        course, queued = self.build([2])
        self.assertEqual(queued, len(outline.MODULES[1][2]))
        self.assertEqual({b.week for b in course.blocks.all()}, {2})

    def test_running_again_leaves_drafted_blocks_and_retries_the_rest(self):
        course, _ = self.build()
        done = course.blocks.first()
        Objective.objects.create(block=done, text="Do it", notes="Notes", position=1)
        self.start.reset_mock()
        again, queued = self.build()
        self.assertEqual(again.pk, course.pk)
        self.assertEqual(queued, total() - 1)
        self.assertEqual(course.blocks.count(), total())
        self.assertNotIn(done.title, [call.args[0].title for call in self.start.call_args_list])

    def test_it_waits_while_three_drafts_are_running(self):
        waits = []

        def wait():
            waits.append(1)
            DraftJob.objects.all().delete()

        course = None
        with mock.patch("courses.management.commands.build_maths_course.DraftJob.active") as active:
            counts = iter([3] + [0] * 100)
            active.return_value.filter.return_value.count.side_effect = lambda: next(counts)
            active.return_value.filter.return_value.exists.return_value = False
            course, queued = build(self.user, {2}, wait=wait, say=lambda text: None)
        self.assertEqual(len(waits), 1)
        self.assertEqual(queued, len(outline.MODULES[1][2]))


class UkTermsTests(DraftingTestCase):
    reply = Draft(title="Gradients", objectives=[DraftObjective(objective="Find the gradient of $y = x^2$",
                                                                notes=["It is $2x$."], code_examples=[])])

    def system_for(self, kind):
        self.course.calculation_kind = kind
        self.course.save()
        job = DraftJob.objects.create(block=self.block, kind="txt", rights_confirmed_at=timezone.now())
        from drafting import uploads
        uploads.save(job.pk, b"The slope of the line y = x squared is found by differentiating. " * 6)
        with mock.patch.object(client, "ask", return_value=self.reply) as ask:
            jobs.run(job.pk)
        return ask.call_args_list[0].kwargs["system"]

    def test_an_algebra_course_is_drafted_in_uk_a_level_terms(self):
        self.assertIn(UK_MATHS, self.system_for(Course.CalculationKind.ALGEBRA))

    def test_other_courses_are_drafted_as_before(self):
        self.assertNotIn(UK_MATHS, self.system_for(Course.CalculationKind.NUMERICAL))

    def test_the_terms_ask_for_uk_words_and_a_level_scope(self):
        for word in ("gradient (not slope)", "surds", "factorising", "modulus", "beyond A level"):
            self.assertIn(word, UK_MATHS)
