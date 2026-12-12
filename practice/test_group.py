"""Practising a whole group: its blocks' objectives pooled, least covered first, and pooled figures."""

from django.urls import reverse

from courses.test_lock import LockTestCase
from practice import group
from practice.models import Serving


class GroupPracticeTests(LockTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.student)
        self.home = reverse("course", args=[self.course.pk])
        self.group_one = reverse("practise_group", args=[self.course.pk, 1])

    def opened(self, response):
        self.assertEqual(response.status_code, 302)
        return Serving.objects.get(pk=int(response.url.rstrip("/").split("/")[-1]))

    def answer(self, serving, right):
        chosen = next(i for i, n in enumerate(serving.option_order) if serving.question.options[n]["correct"] == right)
        self.client.post(reverse("question", args=[serving.pk]), {"option": str(chosen)})

    def test_the_course_page_offers_each_group_its_own_practise(self):
        page = self.client.get(self.home)
        self.assertContains(page, f'action="{self.group_one}"')
        self.assertContains(page, 'aria-label="Practise Group 1"')
        self.assertContains(page, 'aria-label="Practise Group 2"')
        self.course.blocks.filter(week=2).update(locked=True)
        self.assertNotContains(self.client.get(self.home), 'aria-label="Practise Group 2"')

    def test_it_starts_in_course_order_and_next_stays_in_the_group(self):
        serving = self.opened(self.client.post(self.group_one))
        self.assertEqual(serving.block, self.first)
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, "Practising Group 1")
        self.assertContains(page, 'aria-label="Your scores for Group 1"')
        self.answer(serving, right=True)
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, f'action="{self.group_one}"')

    def test_the_least_covered_objective_comes_next_whichever_block_it_is_in(self):
        self.answer(self.opened(self.client.post(self.group_one)), right=True)
        self.assertEqual(self.opened(self.client.post(self.group_one)).block, self.second)

    def test_an_open_question_in_the_group_is_returned_to_first(self):
        waiting = self.opened(self.client.post(reverse("practise_next", args=[self.course.pk, self.second.pk])))
        self.assertEqual(self.opened(self.client.post(self.group_one)), waiting)

    def test_locked_blocks_are_left_out(self):
        self.course.blocks.filter(pk=self.first.pk).update(locked=True)
        self.assertEqual(self.opened(self.client.post(self.group_one)).block, self.second)

    def test_a_blocks_own_practise_ends_the_group(self):
        serving = self.opened(self.client.post(self.group_one))
        self.assertIn(group.SESSION, self.client.session)
        self.client.post(reverse("practise_next", args=[self.course.pk, self.first.pk]))
        self.assertNotIn(group.SESSION, self.client.session)
        self.answer(serving, right=True)
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, f'action="{reverse("practise_next", args=[self.course.pk, self.first.pk])}"')
        self.assertNotContains(page, "Practising Group 1")

    def test_a_group_with_nothing_to_practise_says_so(self):
        self.course.blocks.filter(week=1).update(locked=True)
        response = self.client.post(self.group_one)
        self.assertRedirects(response, self.home, fetch_redirect_response=False)

    def test_only_members_may_practise_a_group(self):
        self.client.force_login(self.creator)
        self.assertEqual(self.client.post(self.group_one).status_code, 404)

    def test_the_groups_figures_pool_its_objectives_and_answers(self):
        self.answer(self.opened(self.client.post(self.group_one)), right=True)
        self.answer(self.opened(self.client.post(self.group_one)), right=False)
        page = self.client.get(self.home)
        # Mastery 1 of 2 answers, coverage 1 of 2 objectives: a score of a half times a half.
        self.assertContains(page, "2 blocks · Score 25% · Mastery 50% · Coverage 50%")

    def test_pooled_with_nothing(self):
        self.assertEqual(group.pooled([]).percents, {"mastery": 0, "coverage": 0, "overall": 0})
