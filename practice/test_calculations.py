"""Right answers needed per objective, multiple-choice calculations and the order they are asked in."""

from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from courses.models import Block, Course, Objective
from llm import budget, client
from practice import scoring, selection, tasks, totals
from practice.models import Generation, NumericalTemplate, Question, Report, Serving
from practice.needs import needs
from practice.numerical import bank, jobs_student, template
from practice.test_numerical import GOOD, agreeing, changed, reply
from practice.tests import NOW, PracticeTestCase

DAY = timedelta(days=1)


class OptionTests(SimpleTestCase):
    def test_four_distinct_options_written_alike_with_one_right(self):
        for version in template.draw(GOOD, 8, seed=3):
            options = template.options_for(GOOD, version)
            self.assertEqual(len({o["text"] for o in options}), 4)
            self.assertEqual([o["correct"] for o in options], [True, False, False, False])
            for option in options:
                self.assertRegex(option["text"], r"^\$.+mathrm\{m\}\$$")

    def test_a_likely_mistake_becomes_a_wrong_option_with_its_reason(self):
        data = changed(mistakes=[{"why": "Halves it.", "formula": "v/(2*f)"}])
        options = template.options_for(data, template.draw(data, 1, seed=1)[0])
        self.assertEqual([o.get("why") for o in options if o.get("why")], ["Halves it."])

    def test_a_wrong_option_of_absurd_size_is_not_offered(self):
        data = changed(mistakes=[{"why": "Far out.", "formula": "v/f*1e6"}])
        options = template.options_for(data, template.draw(data, 1, seed=1)[0])
        self.assertEqual((len(options), [o for o in options if o.get("why")]), (4, []))


class TallyTests(SimpleTestCase):
    def tally(self, successes, need, half_life=14):
        return scoring.tally(successes, need, NOW, half_life)

    def test_every_required_answer_counts_equally(self):
        self.assertEqual(self.tally([(1, "mcq", NOW), (2, "num", NOW)], (1, 3)).coverage, 0.5)
        self.assertEqual(self.tally([(1, "mcq", NOW), (3, "mcq", NOW)], (1, 1)).coverage, 0.5)
        self.assertEqual(self.tally([(1, "mcq", NOW)], (1, 0)).coverage, 1)

    def test_one_question_counts_once_and_the_latest_time_is_used(self):
        found = self.tally([(2, "num", NOW - 14 * DAY), (2, "num", NOW)], (0, 2))
        self.assertEqual((found.have, found.coverage), ((0, 1), 0.5))

    def test_each_answer_fades_by_itself(self):
        found = self.tally([(1, "waq", NOW), (2, "num", NOW - 14 * DAY)], (1, 1))
        self.assertAlmostEqual(found.coverage, 0.75)
        self.assertAlmostEqual(found.weakest, 0.5)

    def test_a_calculation_still_counts_where_none_is_now_asked(self):
        self.assertEqual(self.tally([(2, "num", NOW)], (1, 0)).coverage, 1)


class CalculationTestCase(PracticeTestCase):
    def setUp(self):
        super().setUp()
        Course.objects.filter(pk=self.course.pk).update(calculations=True, written_answers=False)
        Objective.objects.filter(block=self.block).update(notes=r"$v = f\lambda$")
        self.reload()
        patch = mock.patch.object(tasks.write_numerical, "delay")
        self.numbers = patch.start()
        self.addCleanup(patch.stop)

    def reload(self):
        self.course.refresh_from_db()
        self.block = Block.objects.get(pk=self.block.pk)
        for objective in (self.first, self.second):
            if Objective.objects.filter(pk=objective.pk).exists():
                objective.refresh_from_db()

    def stock(self, objective=None, data=GOOD):
        bank.store(objective or self.first, [data])
        return NumericalTemplate.objects.latest("pk")

    def answer(self, right=True):
        """Serve what comes next and answer it. Returns (objective position, "c" or "n")."""
        self.start()
        serving = Serving.objects.get(submitted_at=None)
        self.client.post(reverse("question", args=[serving.pk]), {"option": self.positions(serving, right)})
        serving.refresh_from_db()
        self.assertIsNotNone(serving.submitted_at)
        return serving.objective.position, "n" if serving.question.kind == "num" else "c"


class NeedsTests(CalculationTestCase):
    def wanted(self):
        self.reload()
        return list(needs(self.block, [self.first, self.second]).values())

    def test_defaults_come_from_the_course_and_an_objective_can_differ(self):
        self.assertEqual(self.wanted(), [(1, 1), (1, 1)])
        Course.objects.filter(pk=self.course.pk).update(numerical_needed=2)
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=0, numerical_needed=3)
        self.assertEqual(self.wanted(), [(0, 3), (1, 2)])

    def test_no_numbers_without_calculations_or_anything_to_calculate(self):
        Objective.objects.filter(pk=self.second.pk).update(no_calculation=True)
        self.assertEqual(self.wanted(), [(1, 1), (1, 0)])
        Objective.objects.filter(block=self.block).update(numerical_needed=2)
        Course.objects.filter(pk=self.course.pk).update(calculations=False)
        self.assertEqual(self.wanted(), [(1, 0), (1, 0)])
        Objective.objects.filter(block=self.block).update(conceptual_needed=0)
        self.assertEqual(self.wanted(), [(1, 0), (1, 0)])

    def test_cohort_totals_use_what_each_objective_needs(self):
        self.attempt(self.first)
        with mock.patch.object(totals, "SMALLEST_REPORTED_GROUP", 1):
            first = totals.course_totals(self.course, NOW)[0][1][0]
        self.assertEqual((first.coverage, first.mastery), (50, 100))


class OrderTests(CalculationTestCase):
    def setUp(self):
        super().setUp()
        self.third = self.objective("Third", 3)
        Objective.objects.filter(block=self.block).update(notes=r"$v = f\lambda$")
        for objective in (self.first, self.second, self.third):
            self.stock(objective)
            for n in range(3):
                self.question(objective, stem=f"Idea {n} of {objective.position}?")

    def test_each_idea_is_followed_by_its_sum(self):
        asked = [self.answer() for _ in range(6)]
        self.assertEqual(asked, [(1, "c"), (1, "n"), (2, "c"), (2, "n"), (3, "c"), (3, "n")])
        self.assertEqual(self.score(timezone.now()).percents["coverage"], 100)

    def test_a_wrong_answer_moves_on_and_comes_back_later(self):
        asked = [self.answer(), self.answer(right=False)]
        self.assertEqual(asked[1], (1, "n"))
        following = [self.answer() for _ in range(4)]
        self.assertNotEqual(following[0][0], 1)
        # Back after three others have been answered.
        self.assertEqual(following[3], (1, "n"))

    def test_repeated_mistakes_do_not_stop_the_others_being_started(self):
        asked = [self.answer(right=False) for _ in range(6)]
        self.assertEqual({position for position, _ in asked}, {1, 2, 3})

    def test_a_missed_calculation_returns_with_new_numbers(self):
        self.answer()
        self.answer(right=False)
        missed = Serving.objects.order_by("pk").last().question
        for _ in range(4):
            self.answer()
        versions = [s.question for s in Serving.objects.order_by("pk") if s.question.template_id == missed.template_id]
        self.assertEqual(len(versions), 2)
        self.assertNotEqual(versions[1], missed)

    def test_students_carry_on_after_everything_is_covered(self):
        asked = [self.answer() for _ in range(10)]
        self.assertEqual({kind for _, kind in asked[6:]}, {"c", "n"})


class SelectionTests(CalculationTestCase):
    def only_first(self):
        self.second.delete()
        self.question()

    def choose(self):
        return selection.choose(self.student, self.block)

    def test_the_calculation_is_written_while_the_idea_is_answered(self):
        self.only_first()
        self.start()
        self.assertEqual(Serving.objects.get().question.kind, "mcq")
        self.numbers.assert_called_once_with(self.first.pk, self.student.pk)

    def test_a_student_is_not_kept_waiting_while_there_is_something_else(self):
        self.attempt(self.first)
        self.question(self.second)
        choice = self.choose()
        self.assertEqual((choice.state, choice.objective), (selection.READY, self.second))

    def test_with_nothing_else_the_student_waits(self):
        self.only_first()
        self.attempt(self.first)
        choice = self.choose()
        self.assertEqual((choice.state, choice.numerical), (selection.WRITING, True))

    def test_a_failure_to_write_still_leaves_something_to_do(self):
        self.only_first()
        self.attempt(self.first)
        Generation.objects.create(objective=self.first, numerical=True, started_at=timezone.now(),
                                  failed_at=timezone.now())
        self.assertEqual(self.choose().state, selection.READY)

    def test_different_kinds_come_first_and_new_numbers_count_when_there_are_no_others(self):
        self.only_first()
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=0, numerical_needed=2)
        self.stock()
        self.stock(data=changed(stem=GOOD["stem"] + " Show it."))
        self.answer()
        self.answer()
        used = [s.question.template_id for s in Serving.objects.all()]
        self.assertEqual(len(set(used)), 2)
        self.answer()
        versions = [s.question_id for s in Serving.objects.all()]
        self.assertEqual(len(set(versions)), 3)

    def test_calculations_are_not_asked_when_switched_off(self):
        self.only_first()
        self.stock()
        Course.objects.filter(pk=self.course.pk).update(calculations=False)
        self.reload()
        self.assertEqual(self.choose().question.kind, "mcq")

    def test_templates_without_versions_are_given_them_at_no_cost(self):
        NumericalTemplate.objects.create(objective=self.first, data=GOOD)
        with mock.patch.object(client, "ask") as ask:
            jobs_student.run(self.first.pk, self.student.pk)
        ask.assert_not_called()
        self.assertEqual(Question.objects.filter(kind="num").count(), bank.VERSIONS)


class AnsweringTests(CalculationTestCase):
    def setUp(self):
        super().setUp()
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=0)
        self.second.delete()
        self.stock(data=changed(mistakes=[{"why": "Halves it.", "formula": "v/(2*f)"}]))
        self.start()
        self.serving = Serving.objects.get()
        self.url = reverse("question", args=[self.serving.pk])

    def test_multiple_choice_with_the_solution_only_afterwards(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'type="radio" name="option"', count=4)
        for secret in ("Worked solution", "dfrac", "Halves it."):
            self.assertNotContains(page, secret)
        self.assertTrue(all("correct" not in o and "why" not in o for o in page.context["options"]))
        self.client.post(self.url, {"option": self.positions(self.serving)})
        done = self.client.get(self.url)
        self.assertContains(done, "<h1>Correct</h1>")
        self.assertContains(done, "Worked solution")
        self.assertNotContains(done, "Halves it.")

    def test_a_calculator_is_offered_while_answering_and_not_after(self):
        page = self.client.get(self.url)
        self.assertContains(page, "data-calculator", count=1)
        self.assertContains(page, "/static/practice/calculator.")
        # It sits outside the form, so pressing Enter in it can never submit the answer.
        form = page.content.decode().split("<form", 1)[1].split("</form>", 1)[0]
        self.assertNotIn("data-calculator", form)
        self.client.post(self.url, {"option": self.positions(self.serving)})
        self.assertNotContains(self.client.get(self.url), "data-calculator")

    def test_the_chosen_mistake_is_explained(self):
        chosen = next(i for i, o in enumerate(self.serving.question.options) if o.get("why"))
        self.client.post(self.url, {"option": [self.serving.option_order.index(chosen)]})
        self.assertContains(self.client.get(self.url), "Halves it.")

    def test_only_one_may_be_chosen(self):
        self.assertContains(self.client.post(self.url, {"option": [0, 1]}), "Choose one answer.")


class NoCalculatorTests(CalculationTestCase):
    def test_a_conceptual_question_has_no_calculator(self):
        self.question(self.first)
        self.start()
        serving = Serving.objects.get(submitted_at=None)
        self.assertEqual(serving.question.kind, "mcq")
        self.assertNotContains(self.client.get(reverse("question", args=[serving.pk])), "data-calculator")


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
        self.assertEqual(needs(self.block, [self.first])[self.first.pk], (1, 0))

    def test_rejections_and_failures_wait_before_trying_again(self):
        for side in (lambda task, **kw: reply(changed(formula="v")), budget.BudgetExceeded("student")):
            Generation.objects.all().delete()
            self.run_job(side)
            self.assertIsNotNone(Generation.objects.get().failed_at)
        self.assertFalse(Question.objects.exists())

    def test_other_questions_are_written_without_sums(self):
        from practice import jobs
        selection.request_questions(self.student, self.first)
        with mock.patch.object(client, "ask", side_effect=client.ModelError("x")) as ask, \
                self.assertLogs("practice.jobs"):
            jobs.run(self.first.pk, self.student.pk)
        self.assertIn("Never ask the student to calculate", ask.call_args.kwargs["system"])


class CreatorTests(CalculationTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.creator)

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, self.block.pk, *args])

    def test_numbers_are_set_per_objective_and_students_are_told(self):
        before = self.block.objectives_version
        url = self.url("objective_needs", self.first.pk)
        self.client.post(url, {"conceptual": "2", "numerical": "3"})
        self.reload()
        self.assertEqual((self.first.conceptual_needed, self.first.numerical_needed), (2, 3))
        self.assertGreater(self.block.objectives_version, before)
        self.client.post(url, {"conceptual": "9", "numerical": "1"})
        self.reload()
        self.assertEqual(self.first.conceptual_needed, 2)
        self.client.post(url, {"conceptual": "", "numerical": ""})
        self.reload()
        self.assertEqual((self.first.conceptual_needed, self.first.numerical_needed), (None, None))
        self.assertContains(self.client.get(self.url("block")), "1 conceptual, 1 numerical")
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(url, {"conceptual": "1"}).status_code, 404)

    def test_course_settings_cannot_leave_objectives_needing_nothing(self):
        url = reverse("course_edit", args=[self.course.pk])
        data = {"title": "G", "written_every": "3", "conceptual_needed": "0", "numerical_needed": "2"}
        self.assertContains(self.client.post(url, data), "at least one right answer")
        self.client.post(url, {**data, "calculations": "on"})
        self.reload()
        self.assertEqual((self.course.conceptual_needed, self.course.numerical_needed), (0, 2))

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


class WarmingTests(CalculationTestCase):
    """Calculations are written ahead of the student, a few objectives at a time."""

    def setUp(self):
        super().setUp()
        self.objectives = [self.first, self.second, self.objective("Third", 3), self.objective("Fourth", 4)]
        Objective.objects.filter(block=self.block).update(notes=r"$v = f\lambda$")
        for objective in self.objectives:
            self.question(objective)
        self.reload()

    def warm(self, now=None):
        selection.warm_calculations(self.student, self.block, now)

    def asked_for(self):
        return {call.args[0] for call in self.numbers.call_args_list}

    def test_the_first_few_objectives_are_started_without_waiting_to_reach_them(self):
        self.warm()
        self.assertEqual(self.asked_for(), {o.pk for o in self.objectives[:selection.WARM_AT_ONCE]})

    def test_no_more_than_a_few_at_once_and_the_next_when_one_is_done(self):
        self.warm()
        self.numbers.reset_mock()
        self.warm()
        self.assertEqual(self.numbers.call_count, 0)
        Generation.objects.filter(objective=self.first).delete()
        self.stock(self.first)
        self.warm()
        self.assertEqual(self.asked_for(), {self.objectives[3].pk})

    def test_objectives_that_have_calculations_are_left_alone(self):
        for objective in self.objectives[:3]:
            self.stock(objective)
        self.warm()
        self.assertEqual(self.asked_for(), {self.objectives[3].pk})

    def test_nothing_is_written_where_calculations_are_off_or_not_asked_for(self):
        Objective.objects.filter(pk=self.first.pk).update(no_calculation=True)
        self.warm()
        self.assertNotIn(self.first.pk, self.asked_for())
        self.numbers.reset_mock()
        Generation.objects.all().delete()
        Course.objects.filter(pk=self.course.pk).update(calculations=False)
        self.reload()
        self.warm()
        self.assertEqual(self.numbers.call_count, 0)

    def test_a_rejected_objective_is_tried_again_in_minutes_then_less_often(self):
        now = timezone.now()
        Generation.objects.create(objective=self.first, numerical=True, started_at=now, failed_at=now, failures=1)
        self.assertFalse(selection._may_write(self.student, self.block, self.first, now + timedelta(minutes=2),
                                              numerical=True))
        self.assertTrue(selection._may_write(self.student, self.block, self.first, now + timedelta(minutes=6),
                                             numerical=True))
        Generation.objects.filter(objective=self.first).update(failures=selection.SOON_RETRIES)
        self.assertFalse(selection._may_write(self.student, self.block, self.first, now + timedelta(minutes=6),
                                              numerical=True))
        self.assertTrue(selection._may_write(self.student, self.block, self.first, now + timedelta(minutes=61),
                                             numerical=True))

    def test_each_failure_is_counted_and_success_clears_the_record(self):
        now = timezone.now()
        Generation.objects.create(objective=self.first, numerical=True, started_at=now)
        jobs_student._failed(self.first.pk)
        jobs_student._failed(self.first.pk)
        self.assertEqual(Generation.objects.get().failures, 2)
        jobs_student._done(self.first.pk)
        self.assertFalse(Generation.objects.exists())
