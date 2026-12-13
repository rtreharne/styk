import math
from xml.etree import ElementTree

from django.test import SimpleTestCase

from practice.figures import spec
from practice.figures.draw import draw
from practice.numerical.formula import Bad

PARABOLA = {"x": {"min": -3, "max": 3, "label": "x"}, "y": {"min": -5, "max": 10, "label": "y"},
            "curves": [{"expr": "x^2 - 4"}], "points": [{"x": 2, "y": 0, "label": "A"}]}


def figure(**more):
    return {**PARABOLA, **more}


def parsed(text):
    return ElementTree.fromstring(text)


class SpecTests(SimpleTestCase):
    def bad(self, data):
        with self.assertRaises(Bad):
            spec.parse(data)

    def test_a_good_description_is_read(self):
        f = spec.parse(PARABOLA)
        self.assertEqual((f.x.low, f.y.high, len(f.curves), f.points[0].label), (-3, 10, 1, "A"))

    def test_nonsense_is_refused(self):
        self.bad("x^2")
        self.bad({**PARABOLA, "extra": 1})
        self.bad({**PARABOLA, "x": {"min": 3, "max": -3, "label": "x"}})
        self.bad({**PARABOLA, "x": {"min": float("nan"), "max": 3, "label": "x"}})
        self.bad({**PARABOLA, "x": {"min": -1e9, "max": 3, "label": "x"}})
        self.bad({**PARABOLA, "x": {"min": True, "max": 3, "label": "x"}})
        self.bad({**PARABOLA, "x": {"min": -3, "max": 3, "label": "<b>x</b>"}})
        self.bad({**PARABOLA, "curves": [], "points": []})

    def test_expressions_are_read_by_our_parser_and_never_run(self):
        for text in ["__import__('os')", "x^2 +", "x*y", "open(1)", "x" * 300]:
            self.bad(figure(curves=[{"expr": text}]))
        self.assertEqual(spec.parse(figure(curves=[{"expr": "3t"}])).curves[0].name, "t")

    def test_limits_on_how_much_is_drawn(self):
        self.bad(figure(curves=[{"expr": "x"}] * 5))
        self.bad(figure(points=[{"x": 0, "y": 0, "label": "A"}] * 9))
        self.bad(figure(lines=[{"x": 1}] * 5))

    def test_points_and_lines_are_checked(self):
        self.bad(figure(points=[{"x": 5, "y": 0, "label": "A"}]))
        self.bad(figure(points=[{"x": 0, "y": 0, "label": "A B"}]))
        self.bad(figure(points=[{"x": 0, "y": 0, "label": "A", "colour": "red"}]))
        self.bad(figure(lines=[{"x": 1, "y": 2}]))
        self.bad(figure(lines=[{}]))
        self.bad(figure(curves=[{"expr": "x", "label": "C"}]))

    def test_ticks_are_round_numbers(self):
        self.assertEqual(spec.nice_ticks(-3, 3), [-3, -2, -1, 0, 1, 2, 3])
        self.assertEqual(spec.nice_ticks(0, 100), [0, 20, 40, 60, 80, 100])
        self.assertEqual(spec.nice_ticks(0, 0.5), [0, 0.1, 0.2, 0.3, 0.4, 0.5])
        # A window of whole numbers is read in whole numbers, however many ticks are allowed.
        self.assertEqual(spec.nice_ticks(-3, 3, 13), [-3, -2, -1, 0, 1, 2, 3])
        self.assertEqual(spec.nice_ticks(-6, 6, 13), list(range(-6, 7)))
        self.assertEqual(spec.nice_ticks(-6, 6), [-6, -4, -2, 0, 2, 4, 6])
        self.assertTrue(all(-5 <= t <= 10 for t in spec.nice_ticks(-5, 10)))
        self.assertLessEqual(len(spec.nice_ticks(-5, 10)), 8)


class DrawTests(SimpleTestCase):
    def test_the_svg_is_well_formed_and_carries_no_styles_or_scripts(self):
        text = draw(PARABOLA).svg
        root = parsed(text)
        self.assertTrue(root.tag.endswith("svg"))
        for forbidden in ("style=", "<script", "onload", "href", "<style"):
            self.assertNotIn(forbidden, text)

    def test_the_curve_is_drawn_through_the_right_places(self):
        text = draw(PARABOLA).svg
        path = next(e for e in parsed(text).iter() if e.get("class") == "fig-curve")
        points = [tuple(map(float, p.split())) for p in path.get("d").replace("M", "").split("L")]
        # At x = 0 the curve is on the y axis, at y = -4: one fifteenth of the way up a scale from -5 to 10.
        middle = min(points, key=lambda p: abs(p[0] - (34 + (360 - 22) / 2 - 17)))
        self.assertAlmostEqual(middle[0], 186, delta=1)
        self.assertAlmostEqual(middle[1], 242 - (-4 + 5) / 15 * (242 - 16), delta=1)

    def test_an_asymptote_breaks_the_curve(self):
        text = draw(figure(curves=[{"expr": "1/x"}], points=[], lines=[{"x": 0}, {"y": 0}])).svg
        path = next(e for e in parsed(text).iter() if e.get("class") == "fig-curve")
        self.assertEqual(path.get("d").count("M"), 2)

    def test_tan_is_broken_at_each_asymptote(self):
        data = {"x": {"min": -5, "max": 5, "label": "x"}, "y": {"min": -4, "max": 4, "label": "y"},
                "curves": [{"expr": "tan(x)"}]}
        path = next(e for e in parsed(draw(data).svg).iter() if e.get("class") == "fig-curve")
        self.assertEqual(path.get("d").count("M"), 5)

    def test_a_curve_with_no_values_in_view_draws_nothing_but_still_works(self):
        data = {**PARABOLA, "curves": [{"expr": "ln(x)", "from": -3, "to": -1}], "points": []}
        path = next(e for e in parsed(draw(data).svg).iter() if e.get("class") == "fig-curve")
        self.assertEqual(path.get("d"), "")

    def test_a_curve_is_dashed_only_when_it_says_so_so_colour_is_not_needed(self):
        text = draw(figure(curves=[{"expr": "x"}, {"expr": "-x", "dashed": True}], points=[])).svg
        self.assertEqual(text.count('class="fig-curve fig-alt"'), 1)
        self.assertEqual(draw(figure(curves=[{"expr": "x"}, {"expr": "-x"}], points=[])).svg.count("fig-alt"), 0)

    def test_a_label_keeps_clear_of_the_axes(self):
        # A point on the x axis: its label would sit on the axis line above or below it.
        text = draw(figure(points=[{"x": 2, "y": 0, "label": "A"}])).svg
        label = next(e for e in parsed(text).iter() if e.get("class") == "fig-label")
        self.assertGreater(abs(float(label.get("y")) - 197.3), 5)

    def test_axes_cross_at_the_origin_only_when_it_is_in_view(self):
        inside = parsed(draw(PARABOLA).svg)
        axes = [e for e in inside.iter() if e.get("class") == "fig-axis"]
        self.assertEqual(sorted(float(a.get("x1")) for a in axes if a.get("y1") == a.get("y2")), [34.0])
        corner = {"x": {"min": 0, "max": 10, "label": "t (s)"}, "y": {"min": 0, "max": 50, "label": "v (m/s)"},
                  "curves": [{"expr": "5t"}]}
        text = draw(corner).svg
        self.assertIn("t (s)", text)
        self.assertNotIn(">O<", text)

    def test_the_text_alternative_gives_what_can_be_seen_but_not_the_equation(self):
        drawn = draw(PARABOLA)
        self.assertIn("x from −3 to 3", drawn.summary)
        self.assertIn("A at (2, 0)", drawn.summary)
        self.assertNotIn("x^2", drawn.summary + drawn.svg)
        self.assertNotIn("4", drawn.summary.replace("(2, 0)", ""))

    def test_the_table_is_worked_out_from_the_same_description(self):
        rows = dict(draw(PARABOLA).table["rows"])
        self.assertEqual(rows[2], [0.0])
        self.assertEqual(rows[3], [5.0])
        self.assertEqual(rows[0], [-4.0])
        table = draw(figure(curves=[{"expr": "1/x"}], points=[])).table
        self.assertEqual(dict(table["rows"])[0], [None])

    def test_a_long_table_is_thinned(self):
        data = {"x": {"min": 0, "max": 1000, "label": "x"}, "y": {"min": 0, "max": 5, "label": "y"},
                "curves": [{"expr": "x/250"}]}
        self.assertLessEqual(len(draw(data).table["rows"]), 13)

    def test_labels_beside_points_never_overlap(self):
        crowded = [{"x": 0, "y": 0, "label": "P"}] * 5
        with self.assertRaises(Bad):
            draw(figure(points=crowded))
        text = draw(figure(points=[{"x": 0, "y": 0, "label": "P"}, {"x": 0.3, "y": 0.2, "label": "Q"}])).svg
        self.assertIn(">P<", text)
        self.assertIn(">Q<", text)

    def test_every_number_is_finite_and_ids_differ_between_figures(self):
        text = draw(figure(curves=[{"expr": "exp(x)"}])).svg
        self.assertNotIn("nan", text)
        self.assertNotIn("inf", text)
        self.assertIn('id="a-clip"', draw(PARABOLA, uid="a").svg)
        self.assertNotIn('id="a-clip"', draw(PARABOLA, uid="b").svg)

    def test_it_is_the_same_every_time(self):
        self.assertEqual(draw(PARABOLA).svg, draw(PARABOLA).svg)
        self.assertTrue(math.isfinite(sum(r[1][0] for r in draw(PARABOLA).table["rows"])))
