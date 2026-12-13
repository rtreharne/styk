import json
from fractions import Fraction
from unittest import mock

from django.test import SimpleTestCase

from practice.figures.draw import draw
from practice.graphs import asks, functions as fn, template as engine, writer
from practice.graphs.functions import Skip
from practice.numerical.formula import Bad


def P(*items):
    return [{"name": n, "low": low, "high": high} for n, low, high in items]


QUAD = {"engine": "graph", "ask": "roots", "function": "(x - p)*(x - q)", "parameters": P(("p", -4, 0), ("q", 1, 4)),
        "constraints": ["p < q"]}
TEMPLATES = {
    "roots": QUAD,
    "y_intercept": {"engine": "graph", "ask": "y_intercept", "function": "(x - p)*(x + q)",
                    "parameters": P(("p", 1, 4), ("q", 1, 4)), "constraints": []},
    "turning_point": {"engine": "graph", "ask": "turning_point", "function": "p*(x - q)^2 + r",
                      "parameters": P(("p", -1, 1), ("q", -3, 3), ("r", -4, 4)), "constraints": ["p != 0"]},
    "asymptote": {"engine": "graph", "ask": "asymptote", "function": "p/(x - q) + r",
                  "parameters": P(("p", 1, 3), ("q", -3, 3), ("r", -3, 3)), "constraints": []},
    "match_equation": {"engine": "graph", "ask": "match_equation", "function": "x^2 + p*x + q",
                       "parameters": P(("p", -4, 4), ("q", -4, 4)), "constraints": []},
    "match_graph": {"engine": "graph", "ask": "match_graph", "function": "x^3 - p*x + q",
                    "parameters": P(("p", 1, 4), ("q", -2, 2)), "constraints": []},
    "transform": {"engine": "graph", "ask": "transform", "function": "(x - p)^2 + q",
                  "parameters": P(("p", -2, 2), ("q", -2, 2)), "constraints": []},
}


def key_of(version):
    return next(o for o in version["options"] if o["correct"])


class FunctionTests(SimpleTestCase):
    def test_text_reads_back_as_the_same_function(self):
        tree = fn.read("2*(x - 3)^2 + 1/2")
        self.assertEqual(fn.read(fn.text_of(tree)), tree)

    def test_parameters_are_filled_in_but_x_and_function_names_are_not(self):
        self.assertEqual(fn.fill("p*x + sin(x) + q", {"p": Fraction(3), "q": Fraction(-2)}), "3*x + sin(x) + (-2)")
        self.assertEqual(fn.compose("x^2 + sin(x)", "x - 2"), "(x - 2)^2 + sin((x - 2))")

    def test_nothing_is_run_from_text(self):
        for text in ["__import__('os')", "x*y", "open(1)", "x +"]:
            with self.assertRaises(Bad):
                fn.read(text)

    def test_roots_and_asymptotes_are_found_exactly(self):
        rat = fn.ratio(fn.read("(x - 2)*(x + 3)/(x - 1)"))
        self.assertEqual(fn.zeros(rat), [-3, 2])
        self.assertEqual(fn.breaks(rat), [1])
        self.assertEqual(fn.at(rat, 0), Fraction(6))
        self.assertIsNone(fn.at(rat, 1))

    def test_irrational_roots_and_holes_are_not_used(self):
        with self.assertRaises(Skip):
            fn.zeros(fn.ratio(fn.read("x^2 - 2")))
        with self.assertRaises(Skip):
            fn.breaks(fn.ratio(fn.read("(x - 1)/(x - 1)")))

    def test_the_turning_point_is_worked_out(self):
        self.assertEqual(fn.stationary(fn.read("2*(x - 3)^2 - 1")), [(3, -1)])
        self.assertEqual(fn.stationary(fn.read("x^3 - 3*x")), [(-1, 2), (1, -2)])
        with self.assertRaises(Skip):
            fn.stationary(fn.read("x^2 + x"))

    def test_the_window_is_whole_numbers_and_never_too_big(self):
        (x0, x1), (y0, y1) = fn.window([fn.read("(x - 2)*(x + 3)")], xs=[-3, 2])
        self.assertTrue(all(isinstance(v, int) for v in (x0, x1, y0, y1)))
        self.assertLessEqual(x1 - x0, 12)
        self.assertLessEqual(y1 - y0, 12)
        self.assertLessEqual(x0, -3)
        with self.assertRaises(Skip):
            fn.window([fn.read("x")], xs=[-20, 20])

    def test_curves_that_look_alike_are_told_from_those_that_differ(self):
        win = ((-4, 4), (-6, 6))
        self.assertFalse(fn.differ(fn.read("x^2"), fn.read("x^2 + 0.01"), win))
        self.assertTrue(fn.differ(fn.read("x^2"), fn.read("-x^2"), win))
        self.assertTrue(fn.differ(fn.read("x^2"), fn.read("(x - 2)^2"), win))

    def test_a_polynomial_is_always_printed_in_one_form(self):
        self.assertEqual(fn.canonical(fn.read("(x - 2)*(x + 3)")), fn.canonical(fn.read("x^2 + x - 6")))


class EveryAskTests(SimpleTestCase):
    def versions(self, name, count=12):
        found = engine.versions_of(TEMPLATES[name], count)
        self.assertGreaterEqual(len(found), engine.FEWEST_VERSIONS, name)
        return found

    def test_each_ask_makes_questions_with_one_right_option_and_three_wrong(self):
        for name in TEMPLATES:
            for version in self.versions(name):
                options = version["options"]
                self.assertEqual(len(options), 4, name)
                self.assertEqual(sum(o["correct"] for o in options), 1, name)
                self.assertEqual(version["kind"], "mcq")
                self.assertTrue(version["question"] and version["solution"])

    def test_no_two_options_are_alike_and_every_wrong_one_says_why(self):
        for name in TEMPLATES:
            for version in self.versions(name):
                shown = [(o["text"], json.dumps(o.get("figure"), sort_keys=True)) for o in version["options"]]
                self.assertEqual(len(set(shown)), 4, name)
                for option in version["options"]:
                    self.assertEqual(bool(option["why"]), not option["correct"], name)

    def test_every_figure_can_be_drawn_and_its_text_alternative_gives_no_equation(self):
        for name in TEMPLATES:
            for version in self.versions(name, 6):
                figures = ([version["figure"]] if version["figure"] else []) + [
                    o["figure"] for o in version["options"] if o.get("figure")]
                self.assertTrue(figures, name)
                for figure in figures:
                    drawn = draw(figure, compact=True)
                    self.assertNotIn("expr", drawn.svg)
                    self.assertNotIn("^", drawn.svg + drawn.summary)

    def test_the_figure_is_never_marked_with_the_answer(self):
        for name in ("roots", "turning_point", "asymptote", "y_intercept"):
            for version in self.versions(name):
                self.assertNotIn("points", version["figure"])
                self.assertNotIn("lines", version["figure"])

    def test_the_wording_is_all_latex_and_renders(self):
        from courses.templatetags.richtext import maths_problem
        from drafting.science import plain_maths
        for name in TEMPLATES:
            for version in self.versions(name):
                texts = [version["question"], version["solution"]] + [
                    o["text"] for o in version["options"] if o["text"]] + [o["why"] for o in version["options"] if o["why"]]
                for text in texts:
                    self.assertIsNone(maths_problem(text), text)
                    self.assertIsNone(plain_maths(text), text)

    def test_it_is_the_same_every_time_for_a_seed(self):
        self.assertEqual(engine.versions_of(QUAD, 5, seed=3), engine.versions_of(QUAD, 5, seed=3))

    def test_draw_is_up_to_the_count_and_all_different(self):
        found = engine.draw(TEMPLATES["turning_point"], 8, seed=1)
        self.assertEqual(len(found), 8)
        self.assertEqual(len({(v["question"], json.dumps(v["figure"], sort_keys=True)) for v in found}), 8)


class KeysTests(SimpleTestCase):
    """Each key is checked against the curve it is read from, not against the code that made it."""

    def test_roots_are_where_the_drawn_curve_meets_the_axis(self):
        for version in engine.versions_of(QUAD, 12):
            curve = fn.read(version["figure"]["curves"][0]["expr"])
            key = key_of(version)["text"]
            roots = {int(r) for r in __import__("re").findall(r"x = (-?\d+)", key)}
            self.assertTrue(roots)
            for r in roots:
                self.assertAlmostEqual(fn.call(curve, r), 0)
            # Every crossing the key names is a real one, and the curve has no other.
            self.assertEqual(roots, set(fn.zeros(fn.ratio(curve))))

    def test_the_turning_point_is_the_lowest_or_highest_the_curve_gets(self):
        for version in engine.versions_of(TEMPLATES["turning_point"], 12):
            curve = fn.read(version["figure"]["curves"][0]["expr"])
            h, k = (int(v) for v in __import__("re").findall(r"-?\d+", key_of(version)["text"]))
            self.assertAlmostEqual(fn.call(curve, h), k)
            sign = 1 if "minimum" in version["question"] else -1
            for x in (h - 1, h + 1, h - 2, h + 2):
                self.assertGreater(sign * fn.call(curve, x), sign * k)

    def test_the_intercept_is_the_value_at_zero(self):
        for version in engine.versions_of(TEMPLATES["y_intercept"], 12):
            curve = fn.read(version["figure"]["curves"][0]["expr"])
            c = int(__import__("re").findall(r"-?\d+", key_of(version)["text"])[1])
            self.assertAlmostEqual(fn.call(curve, 0), c)

    def test_the_asymptote_is_where_the_curve_is_undefined_and_unbounded(self):
        for version in engine.versions_of(TEMPLATES["asymptote"], 12):
            curve = fn.read(version["figure"]["curves"][0]["expr"])
            b = int(__import__("re").findall(r"x = (-?\d+)", key_of(version)["text"])[0])
            self.assertIsNone(fn.call(curve, b))
            self.assertGreater(abs(fn.call(curve, b + 0.001)), 100)

    def test_the_right_graph_is_the_equation_asked_about_and_wrong_ones_are_not(self):
        for version in engine.versions_of(TEMPLATES["match_equation"], 12):
            right = next(o for o in version["options"] if o["correct"])
            shown = fn.read(right["figure"]["curves"][0]["expr"])
            for x in (-2, -1, 0, 1, 2):
                for o in version["options"]:
                    if not o["correct"]:
                        other = fn.read(o["figure"]["curves"][0]["expr"])
                        self.assertTrue(any(abs(fn.call(shown, t) - fn.call(other, t)) > 0.5 for t in range(-3, 4)))
            # The graph options all share one window, so that they can be compared.
            windows = {(json.dumps(o["figure"]["x"]), json.dumps(o["figure"]["y"])) for o in version["options"]}
            self.assertEqual(len(windows), 1)

    def test_the_equation_that_matches_the_graph_is_the_one_drawn(self):
        for version in engine.versions_of(TEMPLATES["match_graph"], 12):
            drawn = fn.read(version["figure"]["curves"][0]["expr"])
            self.assertEqual(fn.canonical(drawn), key_of(version)["text"].removeprefix("$y = ").removesuffix("$"))

    def test_a_transformed_graph_is_the_original_moved_as_the_question_says(self):
        seen = set()
        for version in engine.versions_of(TEMPLATES["transform"], 40):
            original = fn.read(version["figure"]["curves"][0]["expr"])
            moved = fn.read(next(o for o in version["options"] if o["correct"])["figure"]["curves"][0]["expr"])
            stem = version["question"]
            seen.add(stem)
            if "f}(x - " in stem:
                a = int(stem.split("f}(x - ")[1].split(")")[0])
                for x in (-1, 0, 1, 2):
                    self.assertAlmostEqual(fn.call(moved, x), fn.call(original, x - a))
            elif "f}(x + " in stem:
                a = int(stem.split("f}(x + ")[1].split(")")[0])
                for x in (-1, 0, 1, 2):
                    self.assertAlmostEqual(fn.call(moved, x), fn.call(original, x + a))
            elif "f}(x) + " in stem:
                a = int(stem.split("f}(x) + ")[1].split("$")[0])
                self.assertAlmostEqual(fn.call(moved, 1), fn.call(original, 1) + a)
            elif "f}(x) - " in stem:
                a = int(stem.split("f}(x) - ")[1].split("$")[0])
                self.assertAlmostEqual(fn.call(moved, 1), fn.call(original, 1) - a)
        self.assertGreater(len(seen), 4)

    def test_wrong_options_explain_themselves_truthfully(self):
        for version in engine.versions_of(TEMPLATES["match_graph"], 12):
            for option in version["options"]:
                if option["correct"]:
                    continue
                drawn = fn.read(version["figure"]["curves"][0]["expr"])
                import re
                said = re.search(r"gives \$y = (-?\d+)\$ when \$x = (-?\d+)\$, but the graph is at \$y = (-?\d+)\$", option["why"])
                self.assertTrue(said, option["why"])
                other, x, graph = (int(v) for v in said.groups())
                self.assertAlmostEqual(fn.call(drawn, x), graph)
                self.assertNotEqual(other, graph)


class TemplateCheckTests(SimpleTestCase):
    def bad(self, **change):
        with self.assertRaises(Bad):
            engine.Template({**QUAD, **change})

    def test_a_template_is_checked(self):
        self.bad(ask="sketch")
        self.bad(function="(x - p)*(x - z)")
        self.bad(function="__import__('os')")
        self.bad(function="(x - p)*(x - q)" + "+1" * 100)
        self.bad(parameters=P(("p", 0, 99), ("q", 1, 4)))
        self.bad(parameters=P(("a", 0, 1), ("q", 1, 4)))
        self.bad(parameters=P(("p", 0, 1), ("p", 1, 4)))
        self.bad(parameters=P(("p", 3, 1), ("q", 1, 4)))
        self.bad(constraints=["p < q < 3"])
        self.bad(constraints=["p < z"])

    def test_constraints_keep_the_numbers_apart(self):
        template = engine.Template(QUAD)
        self.assertTrue(template.allowed({"p": -1, "q": 2}))
        self.assertFalse(template.allowed({"p": 2, "q": 1}))

    def test_a_template_that_makes_too_few_good_questions_is_refused(self):
        poor = {**QUAD, "function": "x^2 + p + q", "parameters": P(("p", 1, 2), ("q", 1, 2)), "constraints": []}
        with self.assertRaises(Bad):
            engine.sample(poor)
        self.assertEqual(len(engine.sample(QUAD, 3)), 3)

    def test_a_function_whose_answers_are_not_whole_makes_nothing(self):
        irrational = {**QUAD, "function": "x^2 - p", "parameters": P(("p", 2, 3)), "constraints": []}
        self.assertEqual(engine.versions_of(irrational, 10), [])


class WriterTests(SimpleTestCase):
    def batch(self, *items):
        return writer.Batch(templates=[writer.Template(**i) for i in items])

    def write(self, batch, existing=()):
        with mock.patch.object(writer.client, "ask", return_value=batch) as ask:
            result = writer.write("Sketch graphs", "Notes", list(existing), payer=None)
        return result, ask

    def test_good_templates_are_kept_with_a_line_for_the_creator(self):
        item = {k: v for k, v in QUAD.items() if k != "engine"}
        (passed, rejected), ask = self.write(self.batch(item))
        self.assertEqual(len(passed), 1)
        self.assertEqual(passed[0]["engine"], "graph")
        self.assertIn("(x - p)*(x - q)", passed[0]["stem"])
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(rejected, [])

    def test_bad_ones_are_rejected_with_a_reason_and_repeats_are_dropped(self):
        good = {k: v for k, v in QUAD.items() if k != "engine"}
        bad = {**good, "function": "(x - p)*(x - z)"}
        (passed, rejected), _ = self.write(self.batch(good, bad, good))
        self.assertEqual(len(passed), 1)
        self.assertEqual(len(rejected), 2)
        self.assertIn("asks the same as another", rejected)
        (passed, rejected), _ = self.write(self.batch(good), existing=[QUAD])
        self.assertEqual(passed, [])

    def test_only_objectives_about_graphs_are_asked(self):
        self.assertTrue(writer.relevant("Sketch the graph of a quadratic", ""))
        self.assertTrue(writer.relevant("Find the roots of a polynomial", "The curve crosses the axis"))
        self.assertFalse(writer.relevant("Expand brackets", "Multiply each term"))

    def test_the_model_is_told_the_asks_and_that_code_does_the_rest(self):
        for ask in engine.ASK_NAMES:
            self.assertIn(ask, writer.SYSTEM)
        self.assertIn("A program draws", writer.SYSTEM)
