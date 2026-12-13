"""Physics line graphs in a course: stored as calculations, shown with their figure, marked like any other."""

from unittest import mock

from django.urls import reverse

from courses.models import Objective
from practice.models import NumericalTemplate, Question, Serving
from practice.numerical import bank, writer as numerical_writer
from practice.plots import writer as plot_writer
from practice.plots.test_plots import RESISTOR, SPEED_UP, batch, reading
from practice.test_calculations import CalculationTestCase


class PlotPracticeTests(CalculationTestCase):
    def setUp(self):
        super().setUp()
        # Only the first objective is asked, with no idea question before its calculation.
        Objective.objects.filter(pk=self.first.pk).update(conceptual_needed=0)
        self.second.delete()
        self.reload()

    def serve(self, data=SPEED_UP):
        bank.store(self.first, [data])
        self.start()
        serving = Serving.objects.get(submitted_at=None)
        return serving, reverse("question", args=[serving.pk])

    def test_a_template_becomes_versions_with_a_figure_that_are_calculations(self):
        bank.store(self.first, [SPEED_UP])
        versions = Question.objects.filter(template__isnull=False)
        self.assertEqual(versions.count(), bank.VERSIONS)
        for question in versions:
            self.assertEqual(question.kind, Question.Kind.NUM)
            self.assertTrue(question.figure)
            self.assertFalse(question.algebraic)
            self.assertFalse(question.multiple)
            self.assertTrue(question.needs_calculator)
            self.assertEqual(len(question.options), 4)

    def test_the_student_sees_the_graph_its_table_and_a_calculator_but_no_answer(self):
        serving, url = self.serve()
        page = self.client.get(url)
        self.assertContains(page, '<svg class="fig"', count=1)
        self.assertContains(page, "Table of values")
        self.assertContains(page, "data-calculator")
        self.assertContains(page, "What is the acceleration of the trolley?")
        for secret in ("Worked solution", "Correct answer", "the wrong way up", "straight sections"):
            self.assertNotContains(page, secret)
        self.assertTrue(all("correct" not in o and "why" not in o for o in page.context["options"]))

    def test_right_is_right_and_a_mistake_is_explained_after_submitting(self):
        serving, url = self.serve()
        wrong = next(p for p, i in enumerate(serving.option_order) if not serving.question.options[i]["correct"]
                     and serving.question.options[i].get("why"))
        self.client.post(url, {"option": [wrong]})
        serving.refresh_from_db()
        self.assertFalse(serving.correct)
        page = self.client.get(url)
        self.assertContains(page, "you chose this")
        self.assertContains(page, "gradient")

    def test_the_right_option_is_marked_right(self):
        serving, url = self.serve(RESISTOR)
        self.client.post(url, {"option": self.positions(serving, True)})
        serving.refresh_from_db()
        self.assertTrue(serving.correct)

    def test_the_creator_sees_the_graph_the_answer_and_how_it_is_made(self):
        bank.store(self.first, [SPEED_UP])
        self.client.force_login(self.creator)
        page = self.client.get(reverse("numerical", args=[self.course.pk, self.block.pk]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "<svg")
        self.assertContains(page, "Answer:")
        self.assertContains(page, "asks: <code>gradient</code> of a line graph")
        self.assertContains(page, "the corners are chosen by the program")

    def test_retiring_a_template_retires_all_its_versions(self):
        bank.store(self.first, [SPEED_UP])
        item = NumericalTemplate.objects.get()
        self.client.force_login(self.creator)
        self.client.post(reverse("numerical_retire", args=[self.course.pk, self.block.pk, item.pk]))
        self.assertFalse(Question.objects.filter(template=item, retired_at=None).exists())


class WritingTests(CalculationTestCase):
    def numerical_batch(self):
        return numerical_writer.Batch(templates=[])

    def test_an_objective_also_gets_plot_templates(self):
        item = {k: v for k, v in SPEED_UP.items() if k != "engine"}
        asked = []

        def ask(task, **kw):
            asked.append(kw["schema"])
            if kw["schema"] is numerical_writer.Batch:
                return self.numerical_batch()
            if kw["schema"] is plot_writer.Batch:
                return batch(SPEED_UP)
            return reading("1")

        with mock.patch.object(numerical_writer.client, "ask", side_effect=ask):
            with mock.patch.object(plot_writer.client, "ask", side_effect=ask):
                passed, rejected = numerical_writer.write("Find acceleration from a velocity-time graph", "The gradient", [], None)
        self.assertIn(plot_writer.Batch, asked)
        # The second reading will not agree with an answer of 1, but the plot template was asked for and checked.
        self.assertEqual(passed, [])
        self.assertEqual(rejected, ["a second solver got a different answer"])

    def test_a_graph_is_asked_about_wherever_one_is_natural_and_not_where_it_is_not(self):
        def run(text, notes):
            asked = []

            def ask(task, **kw):
                asked.append(kw["schema"])
                return self.numerical_batch() if kw["schema"] is numerical_writer.Batch else plot_writer.Batch(templates=[])

            with mock.patch.object(numerical_writer.client, "ask", side_effect=ask):
                numerical_writer.write(text, notes, [], None)
            return asked

        # Physics objectives seldom say "graph": a velocity-time or force-extension quantity is enough.
        for text, notes in (("Calculate the distance travelled", "The area under the velocity-time line"),
                            ("Find the work done by a spring", "From a force-extension line"),
                            ("State how pressure varies with volume", "Pressure is inversely proportional")):
            self.assertEqual(run(text, notes), [numerical_writer.Batch, plot_writer.Batch], text)
        for text, notes in (("State how a star forms", "Gas and dust collapse under gravity"),
                            ("Describe specific latent heat", "Energy is needed to change state")):
            self.assertEqual(run(text, notes), [numerical_writer.Batch], text)

    def test_plot_templates_held_are_not_shown_to_the_numerical_writer_as_stems(self):
        held = {**SPEED_UP, "stem": "Graph: velocity against time"}
        with mock.patch.object(numerical_writer.client, "ask", return_value=self.numerical_batch()) as ask:
            numerical_writer._write_numerical("State Newton's first law", "A body stays at rest", [held], None)
        self.assertNotIn("Graph: velocity", ask.call_args.kwargs["user"])
