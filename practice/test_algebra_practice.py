"""Students answering algebra questions: choose one or choose all that apply, in a calculation's place."""

from unittest import mock

from django.urls import reverse

from courses.models import Course, Membership, Objective
from practice import tasks
from practice.algebra import writer
from practice.algebra.test_template import EQUIVALENT, EXPAND
from practice.models import Generation, NumericalTemplate, Question, Serving
from practice.numerical import bank, jobs_student
from practice.numerical.kinds import writer_for
from practice.test_calculations import CalculationTestCase
from practice.tests import NOW


class AlgebraTestCase(CalculationTestCase):
    def setUp(self):
        super().setUp()
        Course.objects.filter(pk=self.course.pk).update(calculation_kind="algebra")
        Objective.objects.filter(block=self.block).update(notes=r"$(x+1)^2 = x^2 + 2x + 1$")
        # Only the first objective is asked, with no idea question before its calculation.
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=0)
        self.second.delete()
        self.reload()

    def open_question(self):
        self.start()
        serving = Serving.objects.get(submitted_at=None)
        return serving, reverse("question", args=[serving.pk])

    def positions_of(self, serving, right=True):
        return [p for p, i in enumerate(serving.option_order) if serving.question.options[i]["correct"] == right]


class SingleAnswerTests(AlgebraTestCase):
    def setUp(self):
        super().setUp()
        bank.store(self.first, [{"engine": "algebra", **EXPAND}])
        self.serving, self.url = self.open_question()

    def test_it_takes_a_calculations_place_and_is_choose_one(self):
        self.assertEqual(self.serving.question.kind, Question.Kind.NUM)
        page = self.client.get(self.url)
        self.assertContains(page, 'type="radio" name="option"', count=4)
        self.assertContains(page, "Choose one")
        self.assertNotContains(page, "Calculate")

    def test_there_is_no_calculator_for_algebra(self):
        self.assertNotContains(self.client.get(self.url), "data-calculator")

    def test_nothing_that_gives_the_answer_is_sent_first(self):
        page = self.client.get(self.url)
        for secret in ("Worked solution", "Squares each term", "Expanding the bracket"):
            self.assertNotContains(page, secret)
        self.assertTrue(all("correct" not in o and "why" not in o for o in page.context["options"]))

    def test_right_marks_right_and_the_mistake_is_explained(self):
        wrong = next(i for i, o in enumerate(self.serving.question.options) if o.get("why"))
        self.client.post(self.url, {"option": [self.serving.option_order.index(wrong)]})
        done = self.client.get(self.url)
        self.assertContains(done, "<h1>Not correct</h1>")
        self.assertContains(done, self.serving.question.options[wrong]["why"])
        self.assertContains(done, "Worked solution")

    def test_two_cannot_be_chosen(self):
        page = self.client.post(self.url, {"option": [0, 1]})
        self.assertContains(page, "Choose")
        self.serving.refresh_from_db()
        self.assertIsNone(self.serving.submitted_at)


class MultipleAnswerTests(AlgebraTestCase):
    def setUp(self):
        super().setUp()
        bank.store(self.first, [{"engine": "algebra", **EQUIVALENT}])
        self.serving, self.url = self.open_question()

    def submit(self, positions):
        self.client.post(self.url, {"option": positions})
        self.serving.refresh_from_db()
        return self.serving

    def test_it_offers_checkboxes_and_says_all_that_apply(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'type="checkbox" name="option"', count=5)
        self.assertContains(page, "Choose all that apply")
        self.assertNotContains(page, 'type="radio"')
        self.assertEqual(self.serving.question.kind, Question.Kind.NUM)

    def test_exactly_the_right_set_is_right_and_nothing_else_is(self):
        self.assertTrue(self.submit(self.positions_of(self.serving)).correct)

    def test_some_of_the_right_ones_is_not_right(self):
        done = self.submit(self.positions_of(self.serving)[:1])
        self.assertIsNotNone(done.submitted_at)
        self.assertFalse(done.correct)

    def test_a_wrong_one_with_the_right_ones_is_not_right(self):
        chosen = self.positions_of(self.serving) + self.positions_of(self.serving, right=False)[:1]
        self.assertFalse(self.submit(chosen).correct)

    def test_choosing_nothing_is_refused(self):
        page = self.client.post(self.url, {})
        self.serving.refresh_from_db()
        self.assertIsNone(self.serving.submitted_at)
        self.assertEqual(page.status_code, 200)

    def test_the_marked_page_shows_checkboxes_and_the_right_ones(self):
        self.submit(self.positions_of(self.serving))
        done = self.client.get(self.url)
        self.assertContains(done, "<h1>Correct</h1>")
        self.assertContains(done, 'type="checkbox" disabled')
        self.assertContains(done, "Correct answer", count=len(self.positions_of(self.serving)))

    def test_it_counts_towards_coverage_as_a_calculation(self):
        self.submit(self.positions_of(self.serving))
        self.assertEqual(self.score().coverage, 1)


class OrderAndWritingTests(AlgebraTestCase):
    def test_the_idea_comes_first_then_the_worked_question(self):
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=1)
        self.reload()
        self.question(self.first)
        bank.store(self.first, [{"engine": "algebra", **EXPAND}])
        self.assertEqual([self.answer(), self.answer()], [(1, "c"), (1, "n")])

    def test_an_algebra_course_asks_the_algebra_writer_and_not_the_physics_one(self):
        self.assertIs(writer_for(self.course), writer)
        data = {"engine": "algebra", **EXPAND}
        with mock.patch.object(writer, "write", return_value=([data], [])) as ours, \
                mock.patch("practice.numerical.writer.write", side_effect=AssertionError("physics writer used")):
            Generation.objects.create(objective=self.first, numerical=True, started_at=NOW)
            jobs_student.run(self.first.pk, self.student.pk)
        ours.assert_called_once()
        stored = NumericalTemplate.objects.get(objective=self.first)
        self.assertEqual(stored.data["engine"], "algebra")
        self.assertEqual(stored.variants.count(), bank.VERSIONS)
        self.assertFalse(Generation.objects.filter(objective=self.first, numerical=True).exists())

    def test_a_numerical_course_still_asks_the_physics_writer(self):
        Course.objects.filter(pk=self.course.pk).update(calculation_kind="numerical")
        self.course.refresh_from_db()
        from practice.numerical import writer as physics
        self.assertIs(writer_for(self.course), physics)

    def test_the_algebra_writer_is_not_shown_physics_templates(self):
        physics = {"stem": "Sound...", "variables": [], "derived": [], "formula": "1", "answer_kind": "x"}
        seen = []

        def ask(task, **kwargs):
            seen.append(kwargs["user"])
            return writer.Batch(templates=[])

        with mock.patch("practice.algebra.writer.client.ask", side_effect=ask):
            passed, rejected = writer.write("Expand", "Notes", [physics], None)
        self.assertEqual((passed, rejected), ([], []))
        self.assertNotIn("Sound...", seen[0])


class CreatorPageTests(AlgebraTestCase):
    def setUp(self):
        super().setUp()
        bank.store(self.first, [{"engine": "algebra", **EXPAND}, {"engine": "algebra", **EQUIVALENT}])
        self.client.force_login(self.creator)

    def test_the_page_lists_algebra_templates_with_their_options(self):
        page = self.client.get(reverse("numerical", args=[self.course.pk, self.block.pk]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Worked questions")
        self.assertContains(page, "Right option(s):")
        self.assertContains(page, "Likely mistakes")
        self.assertContains(page, "<code>expand</code>")
        self.assertContains(page, "whole numbers from")
        self.assertNotContains(page, "SI units")

    def test_removing_one_retires_every_version(self):
        item = NumericalTemplate.objects.filter(data__relation="expand").get()
        self.client.post(reverse("numerical_retire", args=[self.course.pk, self.block.pk, item.pk]))
        self.assertFalse(item.variants.filter(retired_at=None).exists())

    def test_the_course_says_worked_where_physics_says_numerical(self):
        page = self.client.get(reverse("block", args=[self.course.pk, self.block.pk]))
        self.assertContains(page, "Worked")
        Course.objects.filter(pk=self.course.pk).update(calculation_kind="numerical")
        self.assertNotContains(self.client.get(reverse("block", args=[self.course.pk, self.block.pk])), "Worked questions")

    def test_the_kind_can_be_chosen_and_is_kept_when_a_form_omits_it(self):
        url = reverse("course_edit", args=[self.course.pk])
        base = {"title": "Course", "group_word": "Module", "half_life_days": 14, "written_every": 3,
                "conceptual_needed": 1, "numerical_needed": 1, "calculations": "on"}
        self.assertEqual(self.client.post(url, base).status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.calculation_kind, "algebra")
        self.client.post(url, base | {"calculation_kind": "numerical"})
        self.course.refresh_from_db()
        self.assertEqual(self.course.calculation_kind, "numerical")
        self.assertEqual(self.client.post(url, base | {"calculation_kind": "nonsense"}).status_code, 200)
