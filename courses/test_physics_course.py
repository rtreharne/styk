from unittest import mock

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from courses import physics_outline as outline
from courses.management.commands.build_physics_course import build
from courses.models import Course
from drafting import jobs, uk_terms


def addressed():
    return [(t, a) for _, _, s in outline.MODULES for t, a in s if a]


class PhysicsCourseBuilderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner@example.org", name="O", age_confirmed_at=timezone.now())
        patch = mock.patch("courses.outline_build.start.start")
        self.start = patch.start()
        self.addCleanup(patch.stop)

    def build(self, modules=(1, 2, 3, 4, 5, 6)):
        return build(self.user, set(modules), wait=lambda: None, say=lambda text: None)

    def test_the_course_is_a_numerical_physics_course_in_the_six_modules(self):
        course, queued = self.build()
        self.assertEqual(queued, len(addressed()))
        self.assertEqual((course.group_word, course.calculations, course.calculation_kind, course.a_level_physics),
                         ("Module", True, Course.CalculationKind.NUMERICAL, True))
        self.assertFalse(course.is_published)
        self.assertEqual(set(course.week_titles), {"1", "2", "3", "4", "5", "6"})
        self.assertIn("CC BY-NC-SA 4.0", course.description)
        self.assertIn("not endorsed", course.description)

    def test_blocks_without_an_address_are_not_made_but_keep_the_order_of_those_that_are(self):
        course, _ = self.build()
        self.assertEqual([b.title for b in course.blocks.all()],
                         [t for t, a in addressed()])
        # A block that was made another way takes its place in the outline's order.
        course.blocks.create(title="Equations of motion", week=3, position=99)
        self.build()
        titles = [b.title for b in course.blocks.filter(week=3)]
        self.assertEqual(titles, [t for t, _ in outline.MODULES[2][2] if t in titles])
        self.assertLess(titles.index("Acceleration"), titles.index("Equations of motion"))
        self.assertLess(titles.index("Equations of motion"), titles.index("Free fall"))

    def test_drafting_uses_a_level_physics_wording_for_this_course_only(self):
        course, _ = self.build()
        self.assertIs(jobs._subject(course), uk_terms.PHYSICS)
        course.a_level_physics = False
        self.assertIsNone(jobs._subject(course))
        course.calculation_kind = Course.CalculationKind.ALGEBRA
        self.assertIs(jobs._subject(course), uk_terms.MATHS)
