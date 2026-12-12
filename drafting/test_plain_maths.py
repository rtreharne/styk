"""Maths typed as plain text in a draft is rewritten as LaTeX once, or left out."""

from django.test import SimpleTestCase

from courses.models import Objective
from drafting.draft import Draft, DraftObjective, Rewrites
from drafting.science import plain_maths
from drafting.tests import DraftingTestCase

PHYSICS = "\n".join(
    ["Motion with constant acceleration $a$ links velocity $v$, time $t$ and displacement $s$ by $v = u + at$."]
    + [f"Line {n}: the speed $v$ changes by $\\Delta v$ in time $\\Delta t$ for a trolley on a ramp." for n in range(12)])


def draft(*objectives):
    return Draft(title="Motion", objectives=[DraftObjective(objective=o, notes=list(n), code_examples=[])
                                             for o, n in objectives])


class PlainMathsTests(SimpleTestCase):
    def test_maths_typed_as_text_is_caught(self):
        for text in ("Use v^2 = u^2 + 2as.", "Here v_0 is the start.", "The value x0 is known.",
                     "Then F = ma holds.", "The v-bar is the mean.", "It rises by 3 m s⁻².", "Angle θ is small.",
                     "Heat it to 20 °C."):
            self.assertIsNotNone(plain_maths(text), text)

    def test_latex_code_and_ordinary_prose_pass(self):
        for text in ("Use $v^2 = u^2 + 2as$ when time is not known.", "Set `x = 1` in the code.",
                     "```python\nv0 = 2 ** 3\n```", "A ratio of 2 to 1 costs \\$5.", "Lecture 2, part a2b."):
            self.assertIsNone(plain_maths(text), text)

    def test_maths_that_will_not_render_is_caught(self):
        self.assertIsNotNone(plain_maths(r"Use $\begin{matrix}1\end{matrix}$."))


class DraftingWritesMathsAsLatexTests(DraftingTestCase):
    def setUp(self):
        super().setUp()
        self.upload(content=PHYSICS.encode(), name="motion.txt")

    def test_plain_maths_is_rewritten_as_latex(self):
        job, ask = self.run_job(
            draft(("Use v^2 = u^2 + 2as to find a speed", ["The relation $v^2 = u^2 + 2as$ needs no time."])),
            Rewrites(passages=["Use $v^2 = u^2 + 2as$ to find a speed"]))
        self.assertEqual(job.status, "done")
        self.assertEqual(Objective.objects.get().text, "Use $v^2 = u^2 + 2as$ to find a speed")
        self.assertEqual(ask.call_args_list[1].args[0], "rewrite")
        self.assertIn("LaTeX", ask.call_args_list[1].kwargs["system"])

    def test_what_is_still_plain_is_left_out_and_the_creator_told(self):
        job, _ = self.run_job(
            draft(("Find speeds", ["Good: $v = u + at$.", "Bad: x0 is the start."]),
                  ("Use F = ma", ["Force needs $F = ma$."])),
            Rewrites(passages=["Still bad: x0 is the start.", "Still F = ma"]))
        objective = Objective.objects.get()
        self.assertEqual((objective.text, objective.notes), ("Find speeds", "Good: $v = u + at$."))
        self.assertIn("Left out 2 passage(s) whose maths", job.message)

    def test_material_without_maths_is_not_checked(self):
        self.block.objectives.all().delete()
        from drafting.models import DraftJob
        DraftJob.objects.all().delete()
        self.upload(content=("Words about cells and genes, with no maths in them at all. " * 20).encode(), name="cells.txt")
        job, ask = self.run_job(draft(("Explain the step x0 of the method", ["Plain words only."])))
        self.assertEqual(job.status, "done")
        self.assertEqual(ask.call_count, 1)
