"""Locking a block or a week: one click for the creator; students see it but cannot practise it."""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.models import Course, Membership, Objective
from practice.models import Question, Serving


class LockTestCase(TestCase):
    def setUp(self):
        now = timezone.now()
        self.creator = User.objects.create(email="c@example.org", name="Cee", age_confirmed_at=now)
        self.student = User.objects.create(email="s@example.org", age_confirmed_at=now)
        self.course = Course.objects.create(creator=self.creator, title="Course", published_at=now)
        self.first = self.course.blocks.create(title="Lecture one", position=1, week=1, published_at=now)
        self.second = self.course.blocks.create(title="Lecture two", position=2, week=1, published_at=now)
        self.later = self.course.blocks.create(title="Lecture three", position=3, week=2, published_at=now)
        for block in (self.first, self.second, self.later):
            objective = Objective.objects.create(block=block, text=f"Explain {block.title}", notes="n", position=1)
            Question.objects.create(objective=objective, kind="mcq", stem=f"Why {block.title}?", explanation="e",
                                    options=[{"text": "a", "correct": True}, {"text": "b", "correct": False}])
        Membership.objects.create(course=self.course, user=self.student)

    def lock_block(self, block, locked=True, **headers):
        return self.client.post(reverse("block_lock", args=[self.course.pk, block.pk]),
                                {"locked": "1" if locked else "0"}, headers=headers)

    def lock_week(self, week, locked=True, **headers):
        return self.client.post(reverse("week_lock", args=[self.course.pk, week]),
                                {"locked": "1" if locked else "0"}, headers=headers)

    def refreshed(self):
        for block in (self.first, self.second, self.later):
            block.refresh_from_db()


class CreatorTests(LockTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)

    def test_one_click_locks_and_unlocks_a_block(self):
        response = self.lock_block(self.first)
        self.assertRedirects(response, reverse("course", args=[self.course.pk]) + f"#block-{self.first.pk}",
                             fetch_redirect_response=False)
        self.refreshed()
        self.assertTrue(self.first.locked)
        self.assertFalse(self.second.locked)
        self.lock_block(self.first, locked=False)
        self.refreshed()
        self.assertFalse(self.first.locked)

    def test_one_click_locks_a_whole_week_and_nothing_else(self):
        self.assertEqual(self.lock_week(1, **{"x-styk-lock": "1"}).status_code, 204)
        self.refreshed()
        self.assertEqual([self.first.locked, self.second.locked, self.later.locked], [True, True, False])
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Unlock group")
        self.assertContains(page, "2 blocks · locked")
        self.assertContains(page, f'aria-label="Unlock {self.first.title}"')
        self.assertContains(page, f'aria-label="Unlock {self.second.title}"')
        self.assertContains(page, f'aria-label="Lock {self.later.title}"')
        self.lock_week(1, locked=False)
        self.refreshed()
        self.assertFalse(self.first.locked or self.second.locked)
        self.assertEqual(self.lock_week(9).status_code, 404)

    def test_a_week_partly_locked_says_so_and_offers_to_lock_the_rest(self):
        self.lock_block(self.first)
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "2 blocks · 1 locked")
        self.assertContains(page, "Lock group")

    def test_the_creators_word_for_a_group_is_used_everywhere(self):
        response = self.client.post(reverse("course_edit", args=[self.course.pk]), {
            "title": "Course", "group_word": "  topic  ", "half_life_days": 14, "written_every": 3,
            "conceptual_needed": 1, "numerical_needed": 1})
        self.assertEqual(response.status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.group_word, "Topic")
        self.course.week_titles = {"1": "Cells"}
        self.course.save()
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Topic 1: Cells")
        self.assertContains(page, "Lock topic")
        self.assertNotContains(page, "Week")
        rename = self.client.get(reverse("block_edit", args=[self.course.pk, self.first.pk]))
        self.assertContains(rename, "Topic (optional)")
        self.assertContains(rename, "Title for that topic (optional)")
        self.lock_week(1)
        self.assertContains(self.client.get(reverse("course", args=[self.course.pk])), "Topic 1: Cells is locked.")
        Membership.objects.create(course=self.course, user=self.creator, preview=True)
        self.assertContains(self.client.get(reverse("course_preview", args=[self.course.pk])), "Topic 2")
        bad = self.client.post(reverse("course_edit", args=[self.course.pk]), {
            "title": "Course", "group_word": "<b>", "half_life_days": 14, "written_every": 3,
            "conceptual_needed": 1, "numerical_needed": 1})
        self.assertContains(bad, "Use letters only")

    def test_the_block_page_locks_and_stays_there(self):
        page = reverse("block", args=[self.course.pk, self.first.pk])
        self.assertContains(self.client.get(page), "Week 1 · Ready for students".replace("Week", "Group"))
        response = self.client.post(reverse("block_lock", args=[self.course.pk, self.first.pk]),
                                    {"locked": "1", "back": "block"})
        self.assertRedirects(response, page, fetch_redirect_response=False)
        shown = self.client.get(page)
        self.assertContains(shown, "Locked: students see it but cannot practise it")
        self.assertContains(shown, "Unlock")

    def test_only_the_creator_can_lock(self):
        self.client.force_login(self.student)
        self.assertEqual(self.lock_block(self.first).status_code, 404)
        self.assertEqual(self.lock_week(1).status_code, 404)
        self.refreshed()
        self.assertFalse(self.first.locked)
        self.assertEqual(self.client.get(reverse("block_lock", args=[self.course.pk, self.first.pk])).status_code, 404)

    def test_viewing_as_a_student_shows_the_lock_as_students_meet_it(self):
        self.lock_block(self.first)
        Membership.objects.create(course=self.course, user=self.creator, preview=True)
        page = self.client.get(reverse("course_preview", args=[self.course.pk]))
        self.assertContains(page, "Locked for now")
        self.assertNotContains(page, f'aria-label="Practise {self.first.title}"')
        self.assertContains(page, f'aria-label="Practise {self.second.title}"')
        preview = reverse("course_preview", args=[self.course.pk]) + f"?block={self.first.pk}#block-{self.first.pk}"
        for url in (reverse("practise", args=[self.course.pk, self.first.pk]),):
            self.assertRedirects(self.client.get(url), preview, fetch_redirect_response=False)
        response = self.client.post(reverse("practise_next", args=[self.course.pk, self.first.pk]))
        self.assertRedirects(response, preview, fetch_redirect_response=False)
        self.assertFalse(Serving.objects.filter(block=self.first).exists())


class StudentTests(LockTestCase):
    def setUp(self):
        super().setUp()
        self.first.locked = True
        self.first.save()
        self.client.force_login(self.student)
        self.home = reverse("course", args=[self.course.pk]) + f"?block={self.first.pk}#block-{self.first.pk}"

    def test_a_locked_block_is_shown_with_its_objectives_but_no_practise_button(self):
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Lecture one")
        self.assertContains(page, "Locked for now")
        self.assertContains(page, "Explain Lecture one")
        self.assertNotContains(page, 'aria-label="Practise Lecture one"')
        self.assertContains(page, 'aria-label="Practise Lecture two"')
        self.assertContains(page, "2 blocks · 1 locked for now")

    def test_every_way_in_is_turned_away_kindly(self):
        ways = [reverse("practise", args=[self.course.pk, self.first.pk]),
                reverse("sprint_start", args=[self.course.pk, self.first.pk])]
        for url in ways:
            response = self.client.get(url)
            self.assertRedirects(response, self.home, fetch_redirect_response=False)
        response = self.client.post(reverse("practise_next", args=[self.course.pk, self.first.pk]), follow=True)
        self.assertContains(response, "Lecture one is locked for now")
        self.assertFalse(Serving.objects.filter(block=self.first).exists())

    def test_a_question_already_open_cannot_be_answered_until_unlocked(self):
        self.first.locked = False
        self.first.save()
        self.client.post(reverse("practise_next", args=[self.course.pk, self.first.pk]))
        serving = Serving.objects.get(block=self.first)
        self.first.locked = True
        self.first.save()
        response = self.client.post(reverse("question", args=[serving.pk]), {"option": "0"})
        self.assertRedirects(response, self.home, fetch_redirect_response=False)
        serving.refresh_from_db()
        self.assertIsNone(serving.submitted_at)

    def test_a_script_is_told_rather_than_sent_a_page(self):
        status = reverse("practise_status", args=[self.course.pk, self.first.pk])
        response = self.client.get(status, headers={"accept": "application/json"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"locked": True})

    def test_the_block_link_joins_but_does_not_open_a_question(self):
        newcomer = User.objects.create(email="n@example.org", age_confirmed_at=timezone.now())
        self.client.force_login(newcomer)
        response = self.client.get(reverse("join_block", args=[self.course.share_token, self.first.pk]))
        self.assertRedirects(response, self.home, fetch_redirect_response=False)
        self.assertTrue(Membership.objects.filter(course=self.course, user=newcomer).exists())
        self.assertFalse(Serving.objects.filter(student=newcomer).exists())

    def test_a_locked_block_leaves_the_course_score(self):
        self.client.post(reverse("practise_next", args=[self.course.pk, self.second.pk]))
        serving = Serving.objects.get(block=self.second)
        right = next(i for i, n in enumerate(serving.option_order) if serving.question.options[n]["correct"])
        self.client.post(reverse("question", args=[serving.pk]), {"option": str(right)})
        page = self.client.get(reverse("course", args=[self.course.pk]))
        # Lecture two at 100%, Lecture three at 0%; Lecture one, locked, does not count.
        self.assertContains(page, "Your course score: 50%")


class GroupWordTests(LockTestCase):
    """The creator says what a group is called, and every page uses that word."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)

    def test_the_word_is_used_on_the_pages_and_buttons(self):
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Group 1")
        self.assertContains(page, "Lock group")
        self.assertNotContains(page, "Week 1")
        self.course.group_word = "Topic"
        self.course.save()
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Topic 1")
        self.assertContains(page, "Lock topic")
        self.assertNotContains(page, "Lock group")
        self.client.force_login(self.student)
        self.assertContains(self.client.get(reverse("course", args=[self.course.pk])), "Topic 2")

    def test_the_creator_sets_it_and_it_is_tidied(self):
        url = reverse("course_edit", args=[self.course.pk])
        page = self.client.get(url)
        self.assertContains(page, "What to call a group of blocks")
        data = {"title": "Course", "group_word": "  unit  ", "half_life_days": 14, "written_every": 3,
                "conceptual_needed": 1, "numerical_needed": 1}
        self.client.post(url, data)
        self.course.refresh_from_db()
        self.assertEqual(self.course.group_word, "Unit")
        self.assertContains(self.client.post(url, {**data, "group_word": "<b>"}), "Use letters only")
        self.client.post(url, {**data, "group_word": ""})
        self.course.refresh_from_db()
        self.assertEqual(self.course.group_word, "Unit")


class CoursePageTabsTests(LockTestCase):
    """The creator's course page is split into tabs; the one that opens is the one that needs the creator."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)
        self.home = reverse("course", args=[self.course.pk])

    def open_tab(self, page):
        import re
        return re.findall(r'<button[^>]*id="tab-(\w+)"[^>]*aria-selected="true"', page.content.decode())

    def test_every_section_is_a_panel_and_blocks_open_first(self):
        page = self.client.get(self.home)
        self.assertEqual(self.open_tab(page), ["blocks"])
        for name in ("blocks", "add", "sharing", "settings"):
            self.assertContains(page, f'id="{name}" role="tabpanel"')
        self.assertContains(page, 'class="tabpanel inactive" id="sharing"')
        self.assertContains(page, "Edit course settings")
        self.assertContains(page, "Delete this course")

    def test_a_course_with_no_blocks_opens_on_adding_one(self):
        self.course.blocks.all().delete()
        self.assertEqual(self.open_tab(self.client.get(self.home)), ["add"])

    def test_a_form_that_failed_comes_back_on_its_own_tab(self):
        page = self.client.post(reverse("block_new", args=[self.course.pk]), {"url": "https://example.org/page"})
        self.assertEqual(self.open_tab(page), ["add"])
        page = self.client.post(reverse("course_publish", args=[self.course.pk]), {})
        self.assertEqual(self.open_tab(page), ["sharing"])

    def test_sharing_changes_return_to_the_sharing_tab(self):
        for name in ("course_replace_link", "course_unpublish"):
            response = self.client.post(reverse(name, args=[self.course.pk]))
            self.assertRedirects(response, self.home + "#sharing", fetch_redirect_response=False)
