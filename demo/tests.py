from datetime import date, timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.models import Course, Membership
from demo import build, simulate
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
        self.assertGreater(sum(d < 7 for d in ago), sum(21 <= d < 28 for d in ago) * 5)

    def test_use_is_lumpy_with_quiet_weekends_and_a_rush_at_the_end(self):
        weights = dict(simulate.day_weights(date(2026, 10, 4), date(2026, 11, 30)))
        weekend = [w for day, w in weights.items() if day.weekday() >= 5]
        weekday = [w for day, w in weights.items() if day.weekday() < 5]
        self.assertLess(sum(weekend) / len(weekend), 0.15 * sum(weekday) / len(weekday))
        self.assertGreater(weights[date(2026, 11, 30)], 10 * weights[date(2026, 11, 3)])
        self.assertEqual(weights, dict(simulate.day_weights(date(2026, 10, 4), date(2026, 11, 30))))

    def test_the_average_and_spread_can_be_chosen(self):
        now = timezone.now()
        objectives = [0] * 8 + [1] * 7 + [2] * 8
        for average, spread in ((65, 8), (65, 25), (48, 15), (75, 12)):
            _, mean, found = simulate.cohort(1, 300, average, spread, objectives, [(1, 0)] * 23,
                                             self.start_day, now, 14)
            self.assertLess(abs(mean - average), 3, (average, spread, mean))
            self.assertLess(abs(found - spread), 0.2 * spread + 2, (average, spread, found))

    def test_the_record_counts_only_those_who_practised(self):
        demo = self.make()
        page = self.client.get(reverse("engagement", args=[demo.course.pk]))
        self.assertContains(page, f"{demo.summary['practised']} students have practised")
        self.assertNotContains(page, "120 students")

    def test_the_calendar_shades_a_large_class_by_its_own_days(self):
        self.assertEqual(engagement._student_shades([3, 30]), (records.SHADES, records.LEGEND))
        shades, legend = engagement._student_shades([2] * 10 + list(range(10, 70)) + [400])
        self.assertEqual((shades, legend[1]), ((1, 5, 40, 60), "1–4"))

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
        data = {"students": 80, "average": 65, "spread": 18, "start": self.start_day.isoformat()}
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
