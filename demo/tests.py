from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.models import Course, Membership
from demo import build
from demo.models import DemoCourse
from practice import engagement, records, scoring
from practice.models import Question, Serving, SprintName, SprintRun
from practice.tests import PracticeTestCase


@override_settings(DEMO_OPERATOR_EMAIL="cleo@example.org")
class DemoTests(PracticeTestCase):
    def setUp(self):
        super().setUp()
        for objective in (self.first, self.second):
            for n in range(6):
                self.question(objective, stem=f"{objective.text} {n}")
        self.real = self.attempt(self.first)
        self.client.force_login(self.creator)
        self.start_day = timezone.localdate() - timedelta(days=57)

    def make(self, count=120):
        return build.make(self.course, self.creator, count, 65, self.start_day, seed=7)

    def test_a_labelled_copy_with_the_wanted_average_and_the_source_untouched(self):
        before = (self.course.memberships.count(), Serving.objects.filter(block__course=self.course).count(),
                  Question.objects.filter(objective__block__course=self.course).count())
        demo = self.make()
        self.assertEqual(demo.course.title, "G (demo data)")
        self.assertEqual(demo.course.memberships.count(), 120)
        self.assertEqual(before, (self.course.memberships.count(),
                                  Serving.objects.filter(block__course=self.course).count(),
                                  Question.objects.filter(objective__block__course=self.course).count()))
        found = engagement.course_engagement(demo.course)
        self.assertEqual(found["practised"], demo.summary["practised"])
        self.assertLess(abs(found["score"] - 65), 4)
        self.assertEqual(demo.summary["practised"], 120 - round(120 * 50 / 520))
        self.assertTrue(0 < demo.summary["sprinters"] < 20)
        self.assertTrue(SprintRun.objects.filter(block__course=demo.course, points__gt=0).exists())

    def test_the_activity_rises_to_today_and_never_goes_beyond_now(self):
        demo = self.make()
        times = list(Serving.objects.filter(block__course=demo.course).values_list("submitted_at", flat=True))
        self.assertLessEqual(max(times), timezone.now())
        self.assertGreaterEqual(timezone.localdate(min(times)), self.start_day)
        ago = [(timezone.now() - t).days for t in times]
        self.assertGreater(sum(d < 7 for d in ago), sum(21 <= d < 28 for d in ago) * 3)

    def test_the_calendar_stretches_for_a_large_class_only(self):
        self.assertEqual(engagement._student_shades(30), (records.SHADES, records.LEGEND))
        shades, legend = engagement._student_shades(440)
        self.assertEqual((shades, legend[-1], legend[1]), ((1, 5, 90, 220), "220+", "1–4"))

    def test_the_bulk_scores_match_the_students_own(self):
        demo = self.make(30)
        block = demo.course.blocks.get()
        block.course = demo.course
        now = timezone.now()
        users = list(User.objects.filter(email__endswith=build.DOMAIN)[:5])
        bulk = scoring.block_scores([u.pk for u in users], block, now)
        for user in users:
            self.assertEqual(bulk[user.pk].percents, scoring.block_score(user, block, now).percents)

    def test_removing_takes_only_what_was_invented(self):
        people = User.objects.count()
        demo = self.make(30)
        self.assertFalse(User.objects.filter(email__endswith=build.DOMAIN, is_active=True).exists())
        self.client.post(reverse("demo_remove", args=[demo.pk]))
        self.assertEqual((User.objects.count(), Course.objects.count(), DemoCourse.objects.count()), (people, 1, 0))
        self.assertEqual((SprintName.objects.count(), SprintRun.objects.count()), (0, 0))
        self.assertTrue(Serving.objects.filter(pk=self.real.pk).exists())
        self.assertTrue(Membership.objects.filter(course=self.course, user=self.student).exists())

    def test_one_copy_at_a_time_and_nothing_on_a_get(self):
        self.client.get(reverse("demo_make", args=[self.course.pk]))
        self.assertFalse(DemoCourse.objects.exists())
        data = {"students": 80, "average": 65, "start": self.start_day.isoformat()}
        self.client.post(reverse("demo_make", args=[self.course.pk]), data)
        self.client.post(reverse("demo_make", args=[self.course.pk]), data)
        self.assertEqual(DemoCourse.objects.count(), 1)
        page = self.client.get(reverse("demo"))
        self.assertContains(page, "Remove this demo")
        self.assertContains(page, "Sprint scoreboard: ")

    def test_only_the_operator_can_open_or_use_it(self):
        demo = self.make(20)
        urls = [reverse("demo"), reverse("demo_make", args=[self.course.pk]), reverse("demo_remove", args=[demo.pk])]
        self.client.force_login(self.student)
        for url in urls:
            self.assertIn(self.client.post(url).status_code, (404, 405), url)
        with override_settings(DEMO_OPERATOR_EMAIL=""):
            self.client.force_login(self.creator)
            self.assertEqual(self.client.get(reverse("demo")).status_code, 404)
        self.assertEqual(DemoCourse.objects.count(), 1)
