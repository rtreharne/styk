from fractions import Fraction
from unittest import mock

from django.test import SimpleTestCase

from practice.figures.draw import draw
from practice.numerical.formula import Bad
from practice.plots import template as engine, writer


def axis(name, symbol, unit, kind, top):
    return {"name": name, "symbol": symbol, "unit": unit, "kind": kind, "max": top}


SPEED_UP = {
    "engine": "plot", "context": "A trolley is pulled along a straight horizontal track.",
    "x": axis("time", "t", "s", "time", 10), "y": axis("velocity", "v", "m s^-1", "speed", 20),
    "shape": "line", "slope": "up", "through_origin": True, "ask": "gradient",
    "result": {"phrase": "the acceleration of the trolley", "unit": "m s^-2", "kind": "acceleration"},
}
JOURNEY = {**SPEED_UP, "shape": "sections", "slope": "either", "through_origin": False, "ask": "area",
           "context": "A cyclist rides along a straight road.",
           "result": {"phrase": "the distance the cyclist travels", "unit": "m", "kind": "everyday_distance"}}
RESISTOR = {
    "engine": "plot", "context": "A student measures the current through a resistor at different voltages.",
    "x": axis("potential difference", "V", "V", "voltage", 12), "y": axis("current", "I", "A", "current", 0.5),
    "shape": "line", "slope": "up", "through_origin": True, "ask": "inverse_gradient",
    "result": {"phrase": "the resistance of the resistor", "unit": "Ω", "kind": "resistance"},
}
SLOWING = {**SPEED_UP, "slope": "down", "through_origin": False,
           "context": "A van brakes steadily on a straight road.",
           "result": {"phrase": "the acceleration of the van", "unit": "m s^-2", "kind": "acceleration"}}
ALL = {"line": SPEED_UP, "area": JOURNEY, "inverse": RESISTOR, "falling": SLOWING}


def corners_of(version):
    return [tuple(Fraction(repr(v)) for v in corner) for corner in version["figure"]["curves"][0]["path"]]


def y_at(corners, x):
    for (x0, y0), (x1, y1) in zip(corners, corners[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def key_of(version):
    return next(o for o in version["options"] if o["correct"]) if "options" in version else None


class KeyTests(SimpleTestCase):
    def test_each_kind_makes_enough_versions_with_four_options_and_one_right(self):
        for name, data in ALL.items():
            versions = engine.versions_of(data, 12)
            self.assertGreaterEqual(len(versions), engine.FEWEST_VERSIONS, name)
            for version in versions:
                options = engine.options_for(data, version)
                self.assertEqual(len(options), 4, name)
                self.assertEqual(sum(o["correct"] for o in options), 1, name)
                self.assertEqual(len({o["text"] for o in options}), 4, name)
                self.assertTrue(all(o["text"].startswith("$") for o in options), name)

    def test_a_gradient_is_the_rise_over_the_run_of_the_drawn_line(self):
        for version in engine.versions_of(SLOWING, 12):
            (x0, y0), (x1, y1) = corners_of(version)
            self.assertEqual(Fraction(repr(version["answer"])), (y1 - y0) / (x1 - x0))
            self.assertLess(version["answer"], 0)

    def test_the_gradient_of_a_line_through_the_origin_is_its_ratio(self):
        for version in engine.versions_of(SPEED_UP, 12):
            (x0, y0), (x1, y1) = corners_of(version)
            self.assertEqual((x0, y0), (0, 0))
            self.assertEqual(Fraction(repr(version["answer"])), y1 / x1)

    def test_the_reciprocal_gradient_is_the_resistance(self):
        for version in engine.versions_of(RESISTOR, 12):
            (x0, y0), (x1, y1) = corners_of(version)
            self.assertEqual(Fraction(repr(version["answer"])), x1 / y1)
            self.assertIn("gradient", version["solution"])

    def test_an_area_is_summed_from_the_drawn_sections_between_the_two_stated_values(self):
        for version in engine.versions_of(JOURNEY, 12):
            corners = corners_of(version)
            import re
            a, b = (Fraction(m) for m in re.findall(r"t = (\d+(?:\.\d+)?)\\,", version["question"]))
            cuts = [a] + [x for x, _ in corners if a < x < b] + [b]
            total = sum((y_at(corners, p) + y_at(corners, q)) * (q - p) / 2 for p, q in zip(cuts, cuts[1:]))
            self.assertEqual(Fraction(repr(version["answer"])), total)
            self.assertIn("between", version["question"])
            self.assertEqual(version["figure"]["x"]["label"], "t (s)")
            self.assertEqual(version["figure"]["y"]["label"], "v (m/s)")

    def test_a_key_that_is_not_exact_to_three_figures_makes_no_question(self):
        for version in engine.versions_of(JOURNEY, 30):
            self.assertEqual(Fraction(f"{version['answer']:.3g}"), Fraction(repr(version["answer"])))

    def test_the_sections_are_joined_and_not_all_straight(self):
        for version in engine.versions_of(JOURNEY, 20):
            corners = corners_of(version)
            self.assertIn(len(corners), (3, 4))
            slopes = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(corners, corners[1:])]
            self.assertTrue(all(p != q for p, q in zip(slopes, slopes[1:])))

    def test_line_corners_sit_on_grid_lines_so_they_can_be_read(self):
        template = engine.Template(SPEED_UP)
        for version in engine.versions_of(SPEED_UP, 12):
            for x, y in corners_of(version):
                self.assertIn(x, template.x.ticks)
                self.assertIn(y, template.y.ticks)

    def test_the_question_asks_in_words_the_program_wrote(self):
        version = engine.versions_of(SPEED_UP, 1)[0]
        self.assertIn("A trolley is pulled", version["question"])
        self.assertIn("velocity varies with the time", version["question"])
        self.assertIn("What is the acceleration of the trolley?", version["question"])
        self.assertNotIn("between", version["question"])


class WrongOptionTests(SimpleTestCase):
    def test_named_mistakes_are_explained_and_differ_from_the_key(self):
        for data in (SPEED_UP, JOURNEY, RESISTOR, SLOWING):
            for version in engine.versions_of(data, 12):
                wrong = [o for o in engine.options_for(data, version) if not o["correct"]]
                self.assertEqual(len(wrong), 3)
                self.assertTrue(any(o.get("why") for o in wrong))
                self.assertTrue(all(o["text"] != version["shown_answer"] for o in wrong))

    def test_forgetting_the_half_is_offered_for_an_area(self):
        reasons = {m["why"] for v in engine.versions_of(JOURNEY, 12) for m in v["mistakes"]}
        self.assertTrue(any("halve" in r for r in reasons))

    def test_the_gradient_the_wrong_way_up_is_offered(self):
        reasons = {m["why"] for v in engine.versions_of(SLOWING, 12) for m in v["mistakes"]}
        self.assertTrue(any("wrong way up" in r for r in reasons))

    def test_wording_has_no_unicode_symbols_or_plain_text_maths(self):
        for data in ALL.values():
            for version in engine.versions_of(data, 6):
                self.assertIsNone(engine._problem(version))


class FigureTests(SimpleTestCase):
    def test_the_figure_draws_with_values_and_never_the_key(self):
        version = engine.versions_of(SPEED_UP, 1)[0]
        drawn = draw(version["figure"])
        self.assertIn("straight line", drawn.summary)
        self.assertIn("A table of values is given", drawn.summary)
        for word in ("gradient", "acceleration", "area"):
            self.assertNotIn(word, drawn.summary)
        self.assertIn("<path", drawn.svg)

    def test_sections_are_one_line_in_the_description(self):
        version = engine.versions_of(JOURNEY, 1)[0]
        self.assertRegex(draw(version["figure"]).summary, r"A line of [23] straight sections")

    def test_a_path_is_drawn_through_its_corners_and_rejects_bad_ones(self):
        base = {"x": {"min": 0, "max": 10, "label": "t (s)"}, "y": {"min": 0, "max": 20, "label": "v (m/s)"}}
        drawn = draw({**base, "curves": [{"path": [[0, 0], [5, 10], [10, 10]]}]})
        self.assertIn("M", drawn.svg)
        self.assertEqual(drawn.table["rows"][5][1], [10.0])
        for path in ([[0, 0]], [[5, 1], [3, 2]], [[0, 0], [11, 1]], [[0, 0], [1]], [[0, 0], [1, 1], [1, 2]]):
            with self.assertRaises(Bad):
                draw({**base, "curves": [{"path": path}]})
        with self.assertRaises(Bad):
            draw({**base, "curves": [{"path": [[0, 0], [1, 1]], "expr": "x"}]})


class CheckTests(SimpleTestCase):
    def broken(self, **changes):
        data = {**SPEED_UP, **changes}
        with self.assertRaises(Bad):
            engine.Template(data)

    def test_a_result_unit_that_does_not_match_the_axes_is_refused(self):
        self.broken(result={"phrase": "the acceleration of the trolley", "unit": "m s^-1", "kind": "speed"})

    def test_a_result_that_needs_a_unit_conversion_is_refused(self):
        self.broken(x=axis("time", "t", "ms", "time", 10))

    def test_a_kind_that_does_not_suit_its_unit_is_refused(self):
        self.broken(y=axis("velocity", "v", "m s^-1", "mass", 20))

    def test_an_axis_must_end_on_a_round_number(self):
        self.broken(x=axis("time", "t", "s", "time", 37))
        self.broken(x=axis("time", "t", "s", "time", 3))

    def test_the_setting_and_the_result_must_be_plain_words(self):
        self.broken(context="A trolley moves at 5 m per second along a track.")
        self.broken(context="Look at the graph of a trolley moving on a track.")
        self.broken(result={"phrase": "the acceleration $a$", "unit": "m s^-2", "kind": "acceleration"})
        self.broken(x={**SPEED_UP["x"], "symbol": "θ"})
        self.broken(x={**SPEED_UP["x"], "name": "time (s)"})

    def test_both_axes_cannot_share_a_symbol(self):
        self.broken(y=axis("velocity", "t", "m s^-1", "speed", 20))

    def test_only_a_rising_line_can_start_at_the_origin(self):
        self.broken(slope="down")
        self.broken(shape="sections")

    def test_a_sectioned_graph_may_not_describe_stages_the_corners_could_contradict(self):
        base = {**JOURNEY, "ask": "gradient",
                "result": {"phrase": "the acceleration of the cyclist", "unit": "m s^-2", "kind": "acceleration"}}
        engine.Template(base)
        for context in ("A cyclist rides along a straight road and then slows down.",
                        "A cyclist starts from rest on a straight road.",
                        "A cyclist rides along a straight road at a steady speed."):
            with self.assertRaises(Bad):
                engine.Template({**base, "context": context})
        with self.assertRaises(Bad):
            engine.Template({**base, "result": {**base["result"], "phrase": "the acceleration in the final section"}})
        # A straight line may say how the motion goes: it is one line.
        engine.Template({**SPEED_UP, "context": "A trolley starts from rest and speeds up steadily."})

    def test_unknown_asks_are_refused(self):
        self.broken(ask="curvature")

    def test_an_implausible_axis_is_refused(self):
        self.broken(y=axis("velocity", "v", "m s^-1", "speed_of_sound_in_air", 20))

    def test_a_negative_result_is_dropped_where_the_kind_cannot_be_negative(self):
        negative = {**SLOWING, "x": axis("potential difference", "V", "V", "voltage", 12),
                    "y": axis("current", "I", "A", "current", 0.5),
                    "result": {"phrase": "the conductance of the resistor", "unit": "A V^-1", "kind": "current"}}
        with self.assertRaises(Bad):
            engine.Template(negative)

    def test_units_are_written_as_a_school_graph_writes_them(self):
        self.assertEqual(engine.plain_unit("m s^-2"), "m/s²")
        self.assertEqual(engine.plain_unit("m s^-1"), "m/s")
        self.assertEqual(engine.plain_unit("N m^-1"), "N/m")
        self.assertEqual(engine.plain_unit("Ω"), "Ω")
        self.assertEqual(engine.plain_unit("uA"), "µA")
        self.assertEqual(engine.plain_unit("m^-1"), "1/m")
        with self.assertRaises(Bad):
            engine.plain_unit("%")

    def test_sample_and_draw_give_distinct_versions(self):
        found = engine.sample(SPEED_UP, 3)
        self.assertEqual(len(found), 3)
        drawn = engine.draw(SPEED_UP, 8, seed=3)
        self.assertEqual(len({v["question"] + repr(v["figure"]) for v in drawn}), 8)


def reading(expression="1", clear=True, real=True):
    return writer.Solved(enough_information_and_unambiguous=clear, values_physically_realistic_and_consistent=real,
                         problem="", expression=expression)


def batch(*items):
    return writer.Batch(templates=[writer.Template(**{k: v for k, v in i.items() if k not in ("engine", "stem")})
                                   for i in items])


class WriterTests(SimpleTestCase):
    def run_writer(self, templates, solver, existing=()):
        def ask(task, **kw):
            return templates if kw["schema"] is writer.Batch else solver(kw["user"])

        with mock.patch.object(writer.client, "ask", side_effect=ask) as calls:
            return writer.write("Use a graph", "Notes", list(existing), payer=None), calls

    def honest(self, user):
        """Reads the answer from the wording like a careful student would, using the stated key."""
        return reading(self.answer)

    def test_a_template_whose_second_reading_agrees_is_kept(self):
        template = engine.versions_of(SPEED_UP, 2)
        answers = iter(v["answer"] for v in template for _ in range(1))
        (passed, rejected), calls = self.run_writer(
            batch(SPEED_UP), lambda user: reading(str(next(answers))))
        self.assertEqual(len(passed), 1)
        self.assertEqual(passed[0]["engine"], "plot")
        self.assertIn("a straight line", passed[0]["stem"])
        self.assertEqual(rejected, [])
        self.assertEqual(calls.call_count, 1 + writer.READ_AGAIN)

    def test_the_second_reading_gets_the_written_graph_not_the_key(self):
        seen = []
        self.run_writer(batch(SPEED_UP), lambda user: seen.append(user) or reading("1"))
        self.assertIn("<graph>", seen[0])
        self.assertIn("straight line", seen[0])
        self.assertNotIn("Correct", seen[0])

    def test_a_different_second_answer_rejects_it(self):
        (passed, rejected), _ = self.run_writer(batch(SPEED_UP), lambda user: reading("12345"))
        self.assertEqual(passed, [])
        self.assertEqual(rejected, ["a second solver got a different answer"])

    def test_unclear_or_unrealistic_readings_reject_it(self):
        (_, rejected), _ = self.run_writer(batch(SPEED_UP), lambda user: reading(clear=False))
        self.assertEqual(rejected, ["a second reading found it unclear or incomplete"])
        (_, rejected), _ = self.run_writer(batch(SPEED_UP), lambda user: reading(real=False))
        self.assertEqual(rejected, ["a second reading found the physics unrealistic"])

    def test_a_template_the_code_refuses_is_rejected_without_a_second_reading(self):
        bad = {**SPEED_UP, "result": {"phrase": "the acceleration of the trolley", "unit": "m s^-1", "kind": "speed"}}
        (passed, rejected), calls = self.run_writer(batch(bad), lambda user: reading("1"))
        self.assertEqual(passed, [])
        self.assertEqual(calls.call_count, 1)
        self.assertIn("does not match", rejected[0])

    def test_one_that_asks_the_same_as_one_already_held_is_dropped(self):
        held = {**SPEED_UP, "stem": engine.describe(SPEED_UP)}
        (passed, rejected), calls = self.run_writer(batch(SPEED_UP), lambda user: reading("1"), existing=[held])
        self.assertEqual((passed, rejected), ([], ["asks the same as another"]))

    def test_the_model_is_asked_to_vary_the_shape_and_shown_what_is_held(self):
        held = {**SPEED_UP, "stem": engine.describe(SPEED_UP)}
        _, calls = self.run_writer(batch(SPEED_UP), lambda user: reading("1"), existing=[held])
        prompt = calls.call_args_list[0].kwargs["user"]
        self.assertIn("use sections", prompt)
        self.assertIn(held["stem"], prompt)

    def test_the_model_is_told_the_program_does_the_rest(self):
        for ask in engine.ASKS:
            self.assertIn(ask, writer.SYSTEM)
        self.assertIn("A program draws", writer.SYSTEM)
