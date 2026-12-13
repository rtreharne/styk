"""A figure on a question: kept only if it can be drawn, shown with its text alternative, never giving the key."""

from django.urls import reverse

from practice.figures.draw import draw
from practice.models import Question, Serving, SprintRun
from practice.numerical.formula import Bad
from practice.tests import PracticeTestCase

CURVE = {"x": {"min": -3, "max": 3, "label": "x"}, "y": {"min": -5, "max": 10, "label": "y"},
         "curves": [{"expr": "x^2 - 4"}], "points": [{"x": 2, "y": 0, "label": "A"}]}
LINE = {"x": {"min": 0, "max": 10, "label": "t (s)"}, "y": {"min": 0, "max": 50, "label": "v (m/s)"},
        "curves": [{"expr": "5x"}]}
SECRET_EXPR = "x^2 - 4"


class FigureQuestionTestCase(PracticeTestCase):
    def figured(self, stem_figure=CURVE, option_figures=(), **more):
        options = [{"text": f"choice {i}", "correct": i == 0} for i in range(4)]
        for option, figure in zip(options, option_figures):
            option["figure"] = figure
        return Question.objects.create(objective=self.first, kind="mcq", stem="What is the root marked A?",
                                       options=options, figure=stem_figure, explanation="BECAUSE-SECRET", **more)

    def open(self):
        self.start()
        serving = Serving.objects.get(submitted_at=None)
        return serving, reverse("question", args=[serving.pk])


class KeepingTests(FigureQuestionTestCase):
    def test_a_good_figure_is_kept_and_an_undrawable_one_is_not(self):
        self.assertEqual(self.figured().figure["curves"][0]["expr"], SECRET_EXPR)
        with self.assertRaises(Bad):
            self.figured(stem_figure={**CURVE, "curves": [{"expr": "x*y"}]})
        with self.assertRaises(Bad):
            self.figured(stem_figure=None, option_figures=[{"x": {}}])
        self.assertEqual(Question.objects.count(), 1)

    def test_retiring_a_question_does_not_draw_it_again(self):
        question = self.figured()
        Question.objects.filter(pk=question.pk).update(figure={"broken": True})
        question.refresh_from_db()
        from django.utils import timezone
        question.retired_at = timezone.now()
        question.save(update_fields=["retired_at"])
        self.assertIsNotNone(Question.objects.get(pk=question.pk).retired_at)


class StudentPageTests(FigureQuestionTestCase):
    def setUp(self):
        super().setUp()
        self.figured()
        self.serving, self.url = self.open()

    def test_the_figure_is_drawn_with_its_text_alternative_and_a_table(self):
        page = self.client.get(self.url)
        self.assertContains(page, '<svg class="fig"')
        self.assertContains(page, "A graph of y against x")
        self.assertContains(page, "Table of values")
        self.assertContains(page, '<th scope="row">2</th><td>0</td>')

    def test_the_equation_and_the_key_are_never_sent(self):
        page = self.client.get(self.url)
        for secret in (SECRET_EXPR, "x^2", "expr", "Correct answer", "BECAUSE-SECRET"):
            self.assertNotContains(page, secret)
        self.assertNotContains(page, "style=")

    def test_it_is_still_there_after_answering_and_the_answer_works(self):
        self.client.post(self.url, {"option": self.positions(self.serving)})
        self.serving.refresh_from_db()
        self.assertTrue(self.serving.correct)
        page = self.client.get(self.url)
        self.assertContains(page, '<svg class="fig"')
        self.assertContains(page, "BECAUSE-SECRET")

    def test_an_ordinary_question_has_no_figure(self):
        Question.objects.all().delete()
        Serving.objects.all().delete()
        self.question()
        _, url = self.open()
        self.assertNotContains(self.client.get(url), 'class="fig"')


class OptionFigureTests(FigureQuestionTestCase):
    def setUp(self):
        super().setUp()
        self.figured(stem_figure=None, option_figures=[CURVE, LINE, CURVE, LINE])
        self.serving, self.url = self.open()

    def test_each_option_shows_its_graph_inside_its_label_with_its_values_spoken(self):
        page = self.client.get(self.url)
        self.assertContains(page, '<svg class="fig"', count=4)
        self.assertContains(page, "Graph for option 1")
        self.assertContains(page, "Graph for option 4")
        self.assertContains(page, "Values: x = ")
        # A table cannot go inside a label, so none is shown for an option.
        self.assertNotContains(page, "Table of values")
        self.assertNotContains(page, "A table of values is given")

    def test_ids_are_different_for_every_option(self):
        import re
        ids = re.findall(r'id="(o\d+-(?:t|d|clip))"', self.client.get(self.url).content.decode())
        self.assertEqual(len(ids), 12)
        self.assertEqual(len(set(ids)), 12)

    def test_the_key_is_not_in_the_page_but_marking_works_and_shows_the_graphs(self):
        page = self.client.get(self.url)
        self.assertNotContains(page, "Correct answer")
        self.client.post(self.url, {"option": self.positions(self.serving)})
        self.serving.refresh_from_db()
        self.assertTrue(self.serving.correct)
        marked = self.client.get(self.url)
        self.assertContains(marked, '<svg class="fig"', count=4)
        self.assertContains(marked, "Correct answer")


class OtherPageTests(FigureQuestionTestCase):
    def test_the_creator_sees_the_figure_and_cannot_edit_the_question(self):
        question = self.figured(option_figures=[LINE])
        self.client.force_login(self.creator)
        listing = self.client.get(reverse("questions", args=[self.course.pk, self.block.pk]))
        self.assertContains(listing, '<svg class="fig"', count=2)
        self.assertContains(listing, "cannot be edited, only retired")
        edit = reverse("question_edit", args=[self.course.pk, self.block.pk, question.pk])
        self.assertEqual(self.client.get(edit).status_code, 404)
        self.client.post(reverse("question_retire", args=[self.course.pk, self.block.pk, question.pk]))
        question.refresh_from_db()
        self.assertIsNotNone(question.retired_at)

    def test_a_sprint_shows_the_figure_too(self):
        from practice import sprint
        for n in range(sprint.NEEDED + 3):
            self.attempt(question=self.figured(stem_figure=CURVE), ago=__import__("datetime").timedelta(days=1))
        self.client.post(reverse("sprint_start", args=[self.course.pk, self.block.pk]))
        run = SprintRun.objects.latest("pk")
        page = self.client.get(reverse("sprint", args=[run.pk]))
        self.assertContains(page, '<svg class="fig"')
        self.assertNotContains(page, SECRET_EXPR)

    def test_a_figure_that_cannot_be_drawn_says_so_and_the_page_still_works(self):
        question = self.figured()
        Question.objects.filter(pk=question.pk).update(figure={"broken": True})
        _, url = self.open()
        page = self.client.get(url)
        self.assertContains(page, "This figure could not be drawn.")
        self.assertContains(page, 'name="option"', count=4)


class CompactTests(FigureQuestionTestCase):
    def test_a_compact_figure_gives_its_values_in_words_and_the_title_it_is_given(self):
        drawn = draw(LINE, uid="z", compact=True, title="Graph for option 2")
        self.assertIn("Graph for option 2", drawn.svg)
        self.assertIn("Values: t (s) = 0: v (m/s) = 0", drawn.summary)
        self.assertNotIn("table of values is given", drawn.summary)
        self.assertNotIn("5x", drawn.summary + drawn.svg)
