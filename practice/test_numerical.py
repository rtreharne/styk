import copy
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from courses.blocks import add_block
from courses.models import Course, Membership, Objective
from courses.templatetags.richtext import maths_problem
from llm import budget, client
from practice import tasks
from practice.models import NumericalRun, NumericalTemplate, Question
from practice.numerical import jobs, writer
from practice.numerical import template as engine
from practice.numerical.formula import Bad, Boundary, evaluate, holds
from practice.numerical.units import KINDS, UNITS
from practice.plots import writer as plot_writer


def variable(name, unit, kind, low, high, step):
    return {"name": name, "unit": unit, "kind": kind, "low": low, "high": high, "step": step}


GOOD = {
    "stem": r"Sound of frequency [[f]] travels at [[v]]. Calculate its wavelength $\lambda$, in $\mathrm{m}$.",
    "variables": [variable("f", "Hz", "audible_frequency", 200, 2000, 10),
                  variable("v", "m s^-1", "speed_of_sound_in_air", 330, 350, 1)],
    "derived": [], "constraints": [], "formula": "v/f", "answer_unit": "m", "answer_kind": "sound_wavelength",
    "solution": r"$\lambda = \dfrac{v}{f} = \dfrac{[[v]]}{[[f]]}$.",
    "mistakes": [{"why": r"Uses $f/v$.", "formula": "f/v"}],
}


def changed(**changes):
    return {**copy.deepcopy(GOOD), **changes}


class FormulaTests(SimpleTestCase):
    def test_nothing_is_executed(self):
        for formula in ("__import__('os')", "x.__class__", "[1][0]", "(lambda: 1)()", "x if 1 else 2",
                        "pow(2, 3)", "9**9**9", "'a'*3", "x := 2", "1/0", "sqrt(-1)", "1" * 400):
            with self.subTest(formula=formula), self.assertRaises(Bad):
                evaluate(formula, {})

    def test_units_must_agree_and_rounding_down_is_not_trusted_on_a_boundary(self):
        length, time = (1, (1, 0, 0, 0, 0, 0)), (1, (0, 0, 1, 0, 0, 0))
        with self.assertRaises(Bad):
            evaluate("a + t", {"a": length, "t": time})
        with self.assertRaises(Boundary):
            evaluate("floor(0.3/0.1)", {})

    def test_constraints_may_be_comparisons_with_plain_numbers(self):
        values = {"d": (2e-6, (1, 0, 0, 0, 0, 0))}
        for rule, expected in (("d > 4e-7", True), ("d < 4e-7", False), ("d - 1", False), ("2*d >= 4e-6", True)):
            self.assertIs(holds(rule, values), expected, rule)
        for rule in ("1 < d < 2", "d > __import__('os')", "d == 1"):
            with self.assertRaises(Bad):
                holds(rule, values)

    def test_every_unit_can_be_shown_and_every_kind_has_a_unit(self):
        for name in UNITS:
            text = "$" + engine.quantity(2.5e-7, name) + "$"
            self.assertIsNone(maths_problem(text), name)
        dimensions = {dimension for _, dimension, _ in UNITS.values()}
        for kind, (dimension, low, high) in KINDS.items():
            self.assertIn(dimension, dimensions, kind)
            self.assertLess(low, high, kind)


class TemplateTests(SimpleTestCase):
    def rejects(self, data, words):
        with self.assertRaisesMessage(Bad, words):
            engine.versions_of(data)

    def test_code_computes_the_answer_and_writes_the_values(self):
        for version in engine.sample(GOOD):
            self.assertIn(r"\,\mathrm{Hz}$", version["question"])
            self.assertNotIn("[[", version["question"] + version["solution"])
            self.assertIsNone(maths_problem(version["question"], version["solution"]))
        smallest, largest = engine.sample(GOOD)[:2]
        self.assertAlmostEqual(smallest["answer"], 330 / 2000)
        self.assertAlmostEqual(largest["answer"], 350 / 200)

    def test_implausible_values_are_rejected(self):
        variables = [GOOD["variables"][0], variable("v", "m s^-1", "speed_of_sound_in_air", 150, 350, 1)]
        self.rejects(changed(variables=variables), "implausible range")
        self.rejects(changed(answer_kind="visible_wavelength"), "as the answer")
        self.rejects(changed(answer_kind="frequency"), "unit does not suit")

    def test_a_start_at_zero_and_a_deceleration_are_plausible(self):
        for kind in ("length", "everyday_distance", "time"):
            self.assertTrue(engine._plausible(0, kind), kind)
        self.assertFalse(engine._plausible(0, "mass"))
        self.assertFalse(engine._plausible(-1e-3, "length"))
        self.assertTrue(engine._plausible(-3, "acceleration"))
        self.assertTrue(engine._plausible(-20, "speed"))
        self.assertFalse(engine._plausible(-5e4, "acceleration"))

    def test_latex_and_unit_rules(self):
        self.rejects(changed(stem="A wave of [[f]] and [[v]]. Calculate λ."), "not written as LaTeX")
        self.rejects(changed(stem="A wave of [[f]] Hz and [[v]]. Calculate it."), "unit")
        self.rejects(changed(stem=r"Sound of [[f]] in $\mathrm{Hz}$ at [[v]]. Calculate it."), "unit written twice")
        self.rejects(changed(stem="[[f]] and [[v]]. Calculate this and find that."), "more than one")
        self.rejects(changed(formula="v/f*2.0", answer_unit="s"), "unit does not suit")
        self.rejects(changed(formula="v"), "unit")

    def test_the_formula_uses_what_the_question_shows(self):
        self.rejects(changed(stem="Sound travels at [[v]]. Calculate the wavelength."), "exactly the values")

    def test_a_substituted_value_keeps_its_brackets_and_does_not_join_a_number(self):
        text = engine.fill("$3[[a]]$ and $[[a]]^2$", {"a": 4.0}, {"a": "mm"})
        self.assertIn(r"3 \times 4\,\mathrm{mm}", text)
        self.assertIn(r"\left(4\,\mathrm{mm}\right)^2", text)


def reply(*templates):
    return writer.Batch(templates=[writer.Template(**t) for t in templates])


def solved(version_answer=None, expression="1", clear=True, real=True):
    return writer.Solved(enough_information_and_unambiguous=clear, values_physically_realistic_and_consistent=real,
                         problem="", expression=expression)


def agreeing(task, **kwargs):
    """Answers the writing call with GOOD, and solves each version from its own numbers."""
    if task == "questions":
        # Every objective is also asked about line graphs (`practice.plots`); none are wanted here.
        return reply(GOOD) if kwargs["schema"] is writer.Batch else plot_writer.Batch(templates=[])
    import re
    f, v = re.findall(r"\$([\d.]+)\\,", kwargs["user"])[:2]
    return solved(expression=f"{v}/{f}")


class WritingTests(TestCase):
    def setUp(self):
        make = lambda e: User.objects.create_user(e, name="N", age_confirmed_at=timezone.now())
        self.creator, self.student = make("c@example.org"), make("s@example.org")
        self.course = Course.objects.create(creator=self.creator, title="Waves")
        self.block = add_block(self.course, "One")
        self.objective = Objective.objects.create(block=self.block, text="Waves", notes=r"$v = f\lambda$", position=1)
        self.client.force_login(self.creator)
        queue = mock.patch.object(tasks.write_templates, "delay")
        self.queue = queue.start()
        self.addCleanup(queue.stop)

    def url(self, name, *args):
        return reverse(name, args=[self.course.pk, self.block.pk, *args])

    def run_all(self, side_effect=agreeing):
        self.client.post(self.url("numerical_write"))
        run = NumericalRun.objects.first()
        with mock.patch.object(client, "ask", side_effect=side_effect):
            while jobs.step(run.pk):
                pass
        run.refresh_from_db()
        return run

    def test_templates_that_pass_are_kept_for_the_creator_to_read(self):
        run = self.run_all()
        self.assertEqual((run.kept, run.rejected), (1, {}))
        self.assertIsNotNone(run.finished_at)
        self.assertContains(self.client.get(self.url("numerical")), "Calculate its wavelength")
        self.assertEqual(set(Question.objects.values_list("kind", flat=True)), {"num"})

    def test_the_second_reading_can_reject(self):
        for verdict, words in ((solved(real=False), "unrealistic"), (solved(clear=False), "unclear"),
                               (solved(expression="999"), "different answer"),
                               (solved(expression="x+"), "could not be read")):
            def side(task, **kwargs):
                if task == "questions":
                    return reply(GOOD) if kwargs["schema"] is writer.Batch else plot_writer.Batch(templates=[])
                return verdict
            run = self.run_all(side)
            self.assertEqual(run.kept, 0)
            self.assertIn(words, " ".join(run.rejected))
        self.assertFalse(NumericalTemplate.objects.exists())

    def test_the_same_question_is_not_kept_twice(self):
        self.run_all()
        run = self.run_all()
        self.assertEqual(run.kept, 0)
        self.assertEqual(run.rejected, {"asks the same as another": 1})

    def test_running_out_of_allowance_stops_cleanly(self):
        def side(task, **kwargs):
            raise budget.BudgetExceeded("course")
        run = self.run_all(side)
        self.assertEqual(run.message, jobs.OUT_OF_MONEY)
        self.assertIsNotNone(run.finished_at)

    def test_a_second_request_while_writing_does_nothing(self):
        self.client.post(self.url("numerical_write"))
        self.client.post(self.url("numerical_write"))
        self.assertEqual(NumericalRun.objects.count(), 1)

    def test_only_the_creator_sees_or_changes_them(self):
        self.run_all()
        item = NumericalTemplate.objects.get()
        Membership.objects.create(course=self.course, user=self.student)
        self.client.force_login(self.student)
        for method, url in (("get", self.url("numerical")), ("get", self.url("numerical_status")),
                            ("post", self.url("numerical_write")), ("post", self.url("numerical_retire", item.pk))):
            self.assertEqual(getattr(self.client, method)(url).status_code, 404, url)

    def test_removing_and_editing_the_objective_retire_them(self):
        self.run_all()
        item = NumericalTemplate.objects.get()
        self.client.post(self.url("numerical_retire", item.pk))
        item.refresh_from_db()
        self.assertIsNotNone(item.retired_at)
        item.retired_at = None
        item.save()
        self.client.post(self.url("objective_edit", self.objective.pk), {"text": "Waves", "notes": "New."})
        item.refresh_from_db()
        self.assertIsNotNone(item.retired_at)
