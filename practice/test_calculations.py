"""Students answering calculation questions: the share asked, marking, secrecy and writing."""

from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from courses.models import Block, Course, Objective
from llm import budget, client
from practice import selection, tasks
from practice.models import Generation, NumericalTemplate, Question, Report, Serving
from practice.numerical import answer, bank, jobs_student, mix, writer
from practice.test_numerical import GOOD, agreeing, changed, reply
from practice.tests import PracticeTestCase


class ReadingTests(SimpleTestCase):
    def test_the_usual_ways_of_writing_a_number(self):
        for text, power in (("3.2e-4", ""), ("3.2E-4", ""), ("3.2 x 10^-4", ""), ("3.2×10⁻⁴", ""),
                            ("3.2 * 10^(-4)", ""), ("0.00032", ""), (" .00032 ", ""), ("3.2", "-4"),
                            ("3.2", "−4"), ("3.2 x 10-4", "")):
            self.assertAlmostEqual(answer.read(text, power)[0], 3.2e-4, msg=text)
        self.assertEqual(answer.read("12,500")[0], 12500)
        self.assertEqual(answer.read("10^3")[0], 1000)
        self.assertEqual(answer.read("0.25 m s^-1", unit="m s^-1")[0], 0.25)
        self.assertEqual(answer.read("0.25m/s", unit="m s^-1")[0], 0.25)

    def test_anything_else_is_refused_and_not_marked(self):
        for text, power in (("", ""), ("about 3", ""), ("3,2", ""), ("1/2", ""), ("2**3", ""), ("nan", ""),
                            ("1e999", ""), ("3 Hz", ""), ("3e2", "2"), ("3", "x")):
            with self.assertRaises(answer.Unreadable, msg=text):
                answer.read(text, power)

    def test_rounding_is_allowed_and_a_wrong_value_is_not(self):
        for text, value, right in (("0.17", 0.165432, True), ("0.165", 0.165432, True), ("0.2", 0.165432, False),
                                   ("0.18", 0.165432, False), ("100", 104, False), ("104", 104.3, True),
                                   ("-5", 5, False), ("5.0e-3", 5.0e-4, False)):
            self.assertIs(answer.is_right(answer.read(text), value), right, text)


class DueTests(SimpleTestCase):
    def test_the_share_asked_matches_the_setting(self):
        for percent in (0, 25, 50, 85, 100):
            kinds = []
            for _ in range(40):
                kinds.append("num" if mix.due(kinds, percent) else "mcq")
            self.assertAlmostEqual(kinds.count("num") / 40 * 100, percent, delta=3)


class CalculationTestCase(PracticeTestCase):
    def setUp(self):
        super().setUp()
        Course.objects.filter(pk=self.course.pk).update(numerical_share=100, written_answers=False)
        Objective.objects.filter(block=self.block).update(notes=r"$v = f\lambda$")
        self.course.refresh_from_db()
        self.block = Block.objects.get(pk=self.block.pk)
        patch = mock.patch.object(tasks.write_numerical, "delay")
        self.numbers = patch.start()
        self.addCleanup(patch.stop)

    def stock(self, objective=None, data=GOOD):
        bank.store(objective or self.first, [data])
        return NumericalTemplate.objects.latest("pk")

    def choose(self):
        return selection.choose(self.student, self.block)

    def put(self):
        self.stock()
        self.start()
        return Serving.objects.get()

    def post(self, serving, text, power=""):
        return self.client.post(reverse("question", args=[serving.pk]), {"answer": text, "power": power})


class SelectionTests(CalculationTestCase):
    def test_a_template_has_several_versions_each_a_question(self):
        self.stock()
        self.assertEqual(Question.objects.filter(kind="num").count(), bank.VERSIONS)
        self.assertEqual(len(set(Question.objects.values_list("stem", flat=True))), bank.VERSIONS)

    def test_a_missing_calculation_is_written_for(self):
        choice = self.choose()
        self.assertEqual((choice.state, choice.numerical, choice.objective), (selection.WRITING, True, self.first))
        self.start()
        self.numbers.assert_called_once_with(self.first.pk, self.student.pk)
        self.delay.assert_not_called()

    def test_another_question_is_asked_while_calculations_are_written(self):
        self.question()
        choice = self.choose()
        self.assertEqual((choice.state, choice.question.kind), (selection.READY, "mcq"))
        self.assertEqual((choice.top_up, choice.numerical), (self.first, True))

    def test_none_where_the_share_is_zero_or_the_objective_is_not_one_to_calculate(self):
        self.stock()
        self.question()
        for course_share, block_share, numerical in ((0, None, None), (100, 0, None), (100, None, False)):
            Course.objects.filter(pk=self.course.pk).update(numerical_share=course_share)
            Block.objects.filter(pk=self.block.pk).update(numerical_share=block_share)
            Objective.objects.filter(block=self.block).update(numerical=numerical)
            self.block = Block.objects.get(pk=self.block.pk)
            self.assertEqual(self.choose().question.kind, "mcq")

    def test_new_numbers_count_as_seen_until_coverage_fades(self):
        item = self.stock()
        self.stock(self.second)
        served = selection.serve(self.student, self.block, self.choose().question)
        Serving.objects.filter(pk=served.pk).update(submitted_at=timezone.now(), correct=True, chosen=[])
        choice = selection.choose(self.student, self.block, skip=self.second.pk)
        # The one template has been met, so more are wanted rather than new numbers.
        self.assertEqual((choice.state, choice.numerical), (selection.WRITING, True))
        later = selection.choose(self.student, self.block, timezone.now() + timedelta(days=30), skip=self.second.pk)
        self.assertEqual(later.question.template, item)
        self.assertNotEqual(later.question, served.question)

    def test_a_failure_to_write_falls_back_and_is_not_retried_at_once(self):
        Generation.objects.create(objective=self.first, numerical=True, started_at=timezone.now(),
                                  failed_at=timezone.now())
        choice = self.choose()
        self.assertEqual((choice.state, choice.numerical, choice.objective), (selection.WRITING, False, self.first))

    def test_templates_without_versions_are_given_them_at_no_cost(self):
        NumericalTemplate.objects.create(objective=self.first, data=GOOD)
        with mock.patch.object(client, "ask") as ask:
            jobs_student.run(self.first.pk, self.student.pk)
        ask.assert_not_called()
        self.assertEqual(Question.objects.filter(kind="num").count(), bank.VERSIONS)


class AnsweringTests(CalculationTestCase):
    def test_the_answer_and_solution_appear_only_after_submitting(self):
        serving = self.put()
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, 'name="answer"')
        self.assertNotContains(page, "Worked solution")
        self.assertNotContains(page, "dfrac")
        self.assertNotIn("right_answer", page.context)
        self.assertEqual(page.context["question"]["explanation"], "")
        self.post(serving, f"{serving.question.numeric['answer']:.3g}")
        done = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(done, "Worked solution")
        self.assertContains(done, "<h1>Correct</h1>")
        self.assertEqual(self.score(timezone.now()).objectives[0].coverage > 0.99, True)

    def test_a_likely_mistake_is_explained(self):
        self.stock(data=changed(mistakes=[{"why": "Halves it.", "formula": "v/(2*f)"}]))
        self.start()
        serving = Serving.objects.get()
        wrong = serving.question.numeric["mistakes"][0]["value"]
        self.post(serving, f"{wrong:.3g}")
        page = self.client.get(reverse("question", args=[serving.pk]))
        self.assertContains(page, "Not correct")
        self.assertEqual(page.context["comments"], [serving.question.numeric["mistakes"][0]["why"]])

    def test_an_unreadable_answer_is_not_an_attempt(self):
        serving = self.put()
        self.assertContains(self.post(serving, "about three"), "Give just the number")
        serving.refresh_from_db()
        self.assertIsNone(serving.submitted_at)

    def test_a_pasted_answer_counts_for_mastery_only(self):
        serving = self.put()
        self.client.post(reverse("question_left", args=[serving.pk]), {"reason": "clipboard"})
        self.post(serving, f"{serving.question.numeric['answer']:.4g}")
        score = self.score(timezone.now())
        self.assertEqual((score.mastery, score.coverage), (1, 0))


class WritingTests(CalculationTestCase):
    def run_job(self, side_effect=agreeing):
        selection.request_questions(self.student, self.first, numerical=True)
        with mock.patch.object(client, "ask", side_effect=side_effect) as ask:
            jobs_student.run(self.first.pk, self.student.pk)
        return ask

    def test_what_passes_is_ready_to_ask_and_charged_to_the_student(self):
        ask = self.run_job()
        self.assertEqual(Question.objects.filter(kind="num").count(), bank.VERSIONS)
        self.assertFalse(Generation.objects.exists())
        self.assertEqual(ask.call_args_list[0].kwargs["payer"].student, self.student)

    def test_nothing_to_calculate_is_remembered(self):
        self.run_job(lambda task, **kwargs: reply())
        self.first.refresh_from_db()
        self.assertTrue(self.first.no_calculation)
        self.assertNotIn(self.first.pk, mix.capable(self.block, [self.first]))

    def test_rejections_and_failures_wait_before_trying_again(self):
        for side in (lambda task, **kw: reply(changed(formula="v")), budget.BudgetExceeded("student")):
            Generation.objects.all().delete()
            self.run_job(side)
            self.assertIsNotNone(Generation.objects.get().failed_at)
        self.assertFalse(Question.objects.exists())


class CreatorTests(CalculationTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, self.block.pk, *args])

    def test_retiring_a_reported_version_retires_the_template(self):
        item = self.stock()
        version = item.variants.first()
        self.assertNotContains(self.client.get(self.url("questions")), "wavelength")
        Report.objects.create(question=version, student=self.student, reason="wrong")
        self.assertContains(self.client.get(self.url("questions")), "wavelength")
        self.assertEqual(self.client.get(self.url("question_edit", version.pk)).status_code, 404)
        self.client.post(self.url("question_retire", version.pk))
        item.refresh_from_db()
        self.assertIsNotNone(item.retired_at)
        self.assertFalse(Question.objects.filter(retired_at=None).exists())

    def test_removing_a_template_retires_its_versions(self):
        item = self.stock()
        self.client.post(self.url("numerical_retire", item.pk))
        self.assertFalse(Question.objects.filter(retired_at=None).exists())

    def test_the_block_share_overrides_the_course_and_can_be_cleared(self):
        for given, expected in (("40", 40), ("0", 0), ("101", 0), ("", 100)):
            self.client.post(self.url("block_share"), {"share": given})
            self.assertEqual(Block.objects.get(pk=self.block.pk).numerical_percent, expected, given)
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(self.url("block_share"), {"share": "5"}).status_code, 404)

    def test_the_creator_can_say_which_objectives_are_calculated(self):
        Objective.objects.filter(pk=self.first.pk).update(no_calculation=True)
        self.client.post(self.url("objective_edit", self.first.pk),
                         {"text": "First", "notes": "Changed.", "numerical": "false"})
        self.first.refresh_from_db()
        self.assertEqual((self.first.numerical, self.first.no_calculation), (False, False))
