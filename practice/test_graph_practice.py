"""Graph questions in a course: stored as worked questions, shown with their figures, marked like any other."""

import re
from unittest import mock

from django.urls import reverse

from courses.models import Objective
from practice.algebra import writer as algebra_writer
from practice.graphs import template as graph_template, writer as graph_writer
from practice.graphs.test_graphs import TEMPLATES
from practice.models import NumericalTemplate, Question, Serving
from practice.numerical import bank
from practice.test_algebra_practice import AlgebraTestCase


class StoredGraphTests(AlgebraTestCase):
    def serve(self, name):
        bank.store(self.first, [TEMPLATES[name]])
        return self.open_question()

    def test_a_template_becomes_versions_that_carry_their_figures(self):
        bank.store(self.first, [TEMPLATES["roots"]])
        versions = Question.objects.filter(template__isnull=False)
        self.assertEqual(versions.count(), bank.VERSIONS)
        for question in versions:
            self.assertEqual(question.kind, Question.Kind.NUM)
            self.assertTrue(question.figure)
            self.assertTrue(question.algebraic)
            self.assertFalse(question.multiple)
            self.assertEqual(question.prompt, "Choose one")
            self.assertFalse(question.needs_calculator)

    def test_a_figure_in_the_stem_is_shown_and_the_key_is_not(self):
        serving, url = self.serve("roots")
        page = self.client.get(url)
        self.assertContains(page, '<svg class="fig"', count=1)
        self.assertContains(page, "Table of values")
        self.assertContains(page, "Choose one")
        self.assertNotContains(page, "data-calculator")
        for secret in ("Correct answer", "(x - p)", "expr", "Reading along the axis"):
            self.assertNotContains(page, secret)

    def test_right_and_wrong_answers_are_marked_and_the_mistake_is_explained(self):
        serving, url = self.serve("roots")
        wrong = self.positions_of(serving, right=False)[0]
        self.client.post(url, {"option": [wrong]})
        serving.refresh_from_db()
        self.assertFalse(serving.correct)
        page = self.client.get(url)
        self.assertContains(page, "you chose this")
        self.assertContains(page, "Reading along the axis")

    def test_a_right_answer_is_right(self):
        serving, url = self.serve("turning_point")
        self.client.post(url, {"option": self.positions_of(serving)})
        serving.refresh_from_db()
        self.assertTrue(serving.correct)

    def test_graphs_as_options_are_shown_in_their_labels(self):
        serving, url = self.serve("match_equation")
        page = self.client.get(url)
        self.assertContains(page, '<svg class="fig"', count=4)
        self.assertContains(page, "Graph for option 1")
        self.assertNotContains(page, "Correct answer")
        self.client.post(url, {"option": self.positions_of(serving, right=False)[:1]})
        serving.refresh_from_db()
        self.assertFalse(serving.correct)
        marked = self.client.get(url)
        self.assertContains(marked, '<svg class="fig"', count=4)
        self.assertContains(marked, "This is the graph of")

    def test_the_equation_the_graph_is_drawn_from_is_never_in_a_page(self):
        serving, url = self.serve("match_graph")
        page = self.client.get(url).content.decode()
        right = next(o for o in serving.question.options if o["correct"])["text"]
        self.assertNotIn(right.strip("$").replace("y = ", ""), page.replace("&#x27;", "'"))
        self.assertNotIn("^", re.sub(r"<svg.*?</svg>", "", page, flags=re.S).split('<main')[1].split("</form>")[0])


class CreatorPageTests(AlgebraTestCase):
    def test_the_creator_sees_figures_the_right_option_and_how_the_functions_are_chosen(self):
        bank.store(self.first, [TEMPLATES["match_equation"], TEMPLATES["roots"]])
        self.client.force_login(self.creator)
        page = self.client.get(reverse("numerical", args=[self.course.pk, self.block.pk]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "<svg")
        self.assertContains(page, "(right)")
        self.assertContains(page, "asks: <code>match_equation</code>")
        self.assertContains(page, "Worked questions")

    def test_retiring_a_graph_template_retires_all_its_versions(self):
        bank.store(self.first, [TEMPLATES["roots"]])
        item = NumericalTemplate.objects.get()
        self.client.force_login(self.creator)
        self.client.post(reverse("numerical_retire", args=[self.course.pk, self.block.pk, item.pk]))
        self.assertFalse(Question.objects.filter(template=item, retired_at=None).exists())


class WritingTests(AlgebraTestCase):
    def test_an_objective_about_graphs_also_gets_graph_templates(self):
        graph_batch = graph_writer.Batch(templates=[graph_writer.Template(
            **{k: v for k, v in TEMPLATES["roots"].items() if k != "engine"})])
        with mock.patch.object(algebra_writer.client, "ask",
                               side_effect=[algebra_writer.Batch(templates=[]), graph_batch]) as ask:
            passed, rejected = algebra_writer.write("Sketch the graph of a quadratic", "The curve crosses the axis", [], None)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual([t["engine"] for t in passed], ["graph"])

    def test_other_objectives_cost_no_graph_call(self):
        with mock.patch.object(algebra_writer.client, "ask", return_value=algebra_writer.Batch(templates=[])) as ask:
            algebra_writer.write("Expand brackets", "Multiply every term", [], None)
        self.assertEqual(ask.call_count, 1)

    def test_what_is_held_is_not_asked_again(self):
        item = {k: v for k, v in TEMPLATES["roots"].items() if k != "engine"}
        batch = graph_writer.Batch(templates=[graph_writer.Template(**item)])
        with mock.patch.object(algebra_writer.client, "ask", side_effect=[algebra_writer.Batch(templates=[]), batch]):
            passed, _ = algebra_writer.write("Sketch graphs", "Notes", [TEMPLATES["roots"]], None)
        self.assertEqual(passed, [])
