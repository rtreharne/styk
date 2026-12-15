"""Sections: blocks of a group with the same section name are shown, practised and kept in order together."""

from types import SimpleNamespace

from django.urls import reverse
from django.utils import timezone

from courses import blocks as ordering
from courses.models import Objective
from courses.outline_build import section_names_of
from courses.test_lock import LockTestCase
from practice.models import Question, Serving


class SectionTestCase(LockTestCase):
    """Group 1 holds Lecture one and Lecture three in "Alpha", with "Beta"'s Lecture four between them."""

    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.four = self.course.blocks.create(title="Lecture four", position=4, week=1, published_at=now,
                                              section="Beta")
        objective = Objective.objects.create(block=self.four, text="Explain four", notes="n", position=1)
        Question.objects.create(objective=objective, kind="mcq", stem="Why four?", explanation="e",
                                options=[{"text": "a", "correct": True}, {"text": "b", "correct": False}])
        self.first.section = self.second.section = "Alpha"
        self.first.position, self.four.position, self.second.position = 1, 2, 3
        for block in (self.first, self.second, self.four):
            block.save()
        self.later.position = 4
        self.later.save()


class OrderTests(SectionTestCase):
    def titles(self, week=1):
        return [b.title for b in self.course.blocks.filter(week=week)]

    def test_a_section_is_kept_together_in_the_order_of_its_first_block(self):
        self.assertEqual(self.titles(), ["Lecture one", "Lecture four", "Lecture two"])
        ordering.order_by_week(self.course)
        self.assertEqual(self.titles(), ["Lecture one", "Lecture two", "Lecture four"])

    def test_the_course_page_groups_each_week_into_its_sections(self):
        ordering.order_by_week(self.course)
        week = ordering.by_week(self.course, list(self.course.blocks.all()))[0]
        self.assertEqual([(s["name"], [b.title for b in s["blocks"]]) for s in week["sections"]],
                         [("Alpha", ["Lecture one", "Lecture two"]), ("Beta", ["Lecture four"])])

    def test_moving_a_block_stays_inside_its_section(self):
        ordering.order_by_week(self.course)
        ordering.move_block(self.course, self.second, 1)
        self.assertEqual(self.titles(), ["Lecture one", "Lecture two", "Lecture four"])
        ordering.move_block(self.course, self.second, -1)
        self.assertEqual(self.titles(), ["Lecture two", "Lecture one", "Lecture four"])

    def test_blocks_in_no_section_are_a_run_with_no_name(self):
        self.first.section = ""
        self.first.save()
        ordering.order_by_week(self.course)
        week = ordering.by_week(self.course, list(self.course.blocks.all()))[0]
        self.assertEqual([s["name"] for s in week["sections"]], ["", "Beta", "Alpha"])


class CreatorTests(SectionTestCase):
    def setUp(self):
        super().setUp()
        ordering.order_by_week(self.course)
        self.client.force_login(self.creator)

    def test_the_creator_sees_each_section_and_what_needs_attention_in_it(self):
        self.four.published_at = None
        self.four.save()
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "<h4>Alpha</h4>", html=True)
        self.assertContains(page, "<h4>Beta</h4>", html=True)
        self.assertContains(page, "1 block · 1 not published")

    def test_a_section_can_be_set_on_a_block_and_its_blocks_then_sit_together(self):
        response = self.client.post(reverse("block_edit", args=[self.course.pk, self.four.pk]),
                                    {"title": "Lecture four", "week": "1", "section": "  Alpha   "})
        self.assertEqual(response.status_code, 302)
        self.four.refresh_from_db()
        self.assertEqual(self.four.section, "Alpha")
        self.assertEqual([b.title for b in self.course.blocks.filter(week=1)],
                         ["Lecture one", "Lecture two", "Lecture four"])
        week = ordering.by_week(self.course, list(self.course.blocks.all()))[0]
        self.assertEqual([s["name"] for s in week["sections"]], ["Alpha"])


class StudentTests(SectionTestCase):
    def setUp(self):
        super().setUp()
        ordering.order_by_week(self.course)
        self.client.force_login(self.student)
        self.home = reverse("course", args=[self.course.pk])
        self.group_one = reverse("practise_group", args=[self.course.pk, 1])
        self.beta = f"{self.group_one}?section=Beta"

    def opened(self, response):
        self.assertEqual(response.status_code, 302)
        return Serving.objects.get(pk=int(response.url.rstrip("/").split("/")[-1]))

    def test_the_course_page_nests_sections_with_their_own_practise(self):
        page = self.client.get(self.home)
        self.assertContains(page, "<h3>Alpha</h3>", html=True)
        self.assertContains(page, f'action="{self.beta}"')
        self.assertContains(page, 'aria-label="Practise Beta"')
        self.assertContains(page, f'action="{self.group_one}"')

    def test_coming_back_from_a_block_opens_its_section(self):
        page = self.client.get(self.home + f"?block={self.four.pk}")
        self.assertContains(page, '<details class="week section" open>', count=1)

    def test_a_sections_practise_asks_only_its_own_blocks(self):
        self.assertEqual(self.opened(self.client.post(self.beta)).block, self.four)

    def test_a_group_practise_still_covers_every_section(self):
        self.assertEqual(self.opened(self.client.post(self.group_one)).block, self.first)

    def test_next_stays_in_the_section_and_it_is_named_beside_the_question(self):
        serving = self.opened(self.client.post(self.beta))
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, "Practising Beta")
        self.assertContains(page, 'aria-label="Your scores for Beta"')
        chosen = next(i for i, n in enumerate(serving.option_order) if serving.question.options[n]["correct"])
        self.client.post(reverse("question", args=[serving.pk]), {"option": str(chosen)})
        self.assertContains(self.client.get(reverse("question", args=[serving.pk])), f'action="{self.beta}"')

    def test_a_section_with_nothing_to_practise_says_so(self):
        self.four.locked = True
        self.four.save()
        self.assertRedirects(self.client.post(self.beta), self.home, fetch_redirect_response=False)


class OutlineTests(SectionTestCase):
    def test_each_block_takes_the_section_that_started_at_or_before_it(self):
        outline = SimpleNamespace(SECTIONS={1: {"b": "Second", "a": "First"}})
        self.assertEqual(section_names_of(outline, 1, ["x", "a", "y", "b", "z"]),
                         {"x": "", "a": "First", "y": "First", "b": "Second", "z": "Second"})
        self.assertEqual(section_names_of(SimpleNamespace(), 1, ["x"]), {"x": ""})
