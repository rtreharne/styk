"""Score, mastery and coverage on the course page: for the course, each group and each block."""

from django.urls import reverse

from courses.test_lock import LockTestCase
from practice.models import Serving
from practice.scoring import pool


class TotalsTests(LockTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.student)
        self.home = reverse("course", args=[self.course.pk])

    def answer(self, block, right):
        self.client.post(reverse("practise_next", args=[self.course.pk, block.pk]))
        serving = Serving.objects.get(block=block, student=self.student)
        chosen = next(i for i, n in enumerate(serving.option_order) if serving.question.options[n]["correct"] == right)
        self.client.post(reverse("question", args=[serving.pk]), {"option": str(chosen)})

    def test_nothing_practised_shows_nought_everywhere(self):
        page = self.client.get(self.home)
        self.assertContains(page, "Your course score: 0%</strong> · Mastery 0% · Coverage 0%")
        self.assertContains(page, "2 blocks · Score 0% · Mastery 0% · Coverage 0%")
        self.assertContains(page, "Score 0% · Mastery 0% · Coverage 0%</p>", count=3)

    def test_groups_and_the_course_pool_their_blocks(self):
        self.answer(self.first, right=False)
        self.answer(self.second, right=True)
        page = self.client.get(self.home)
        self.assertContains(page, "Score 0% · Mastery 0% · Coverage 0%</p>", count=2)  # one and three
        self.assertContains(page, "Score 100% · Mastery 100% · Coverage 100%</p>", count=1)
        # A group pools its objectives and answers: half the answers right, half the objectives covered.
        self.assertContains(page, "2 blocks · Score 25% · Mastery 50% · Coverage 50%")
        self.assertContains(page, "1 block · Score 0% · Mastery 0% · Coverage 0%")
        # The course likewise: one of two answers right, one of three objectives covered.
        self.assertContains(page, "Your course score: 17%</strong> · Mastery 50% · Coverage 33%")

    def test_a_locked_block_is_left_out_of_its_group_and_the_course(self):
        self.answer(self.first, right=False)
        self.answer(self.second, right=True)
        self.course.blocks.filter(pk=self.first.pk).update(locked=True)
        page = self.client.get(self.home)
        self.assertContains(page, "2 blocks · 1 locked for now · Score 100% · Mastery 100% · Coverage 100%")
        self.assertContains(page, "Your course score: 50%</strong> · Mastery 100% · Coverage 50%")

    def test_a_group_with_every_block_locked_shows_no_figures(self):
        self.course.blocks.filter(week=1).update(locked=True)
        page = self.client.get(self.home)
        self.assertContains(page, "2 blocks · locked for now</span>")
        self.assertContains(page, "Your course score: 0%</strong> · Mastery 0% · Coverage 0%")

    def test_the_frame_says_the_styk_score_and_still_shows_all_three(self):
        self.answer(self.second, right=True)
        page = self.client.get(self.home, headers={"sec-fetch-dest": "iframe"})
        self.assertContains(page, "score: 33%</strong> · Mastery 100% · Coverage 33%")

    def test_no_blocks_to_average(self):
        self.assertEqual(pool([]).percents, {"mastery": 0, "coverage": 0, "overall": 0})
