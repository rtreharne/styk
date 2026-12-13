from django.test import SimpleTestCase
from reportlab.graphics.shapes import PolyLine, String

from practice.figures import pdf
from practice.figures.draw import _Frame
from practice.figures.spec import parse
from practice.numerical.formula import Bad

BASE = {"x": {"min": 0, "max": 10, "label": "t (s)"}, "y": {"min": 0, "max": 20, "label": "v (m/s)"}}


def shapes_of(sheet, kind):
    found = []

    def walk(node):
        for child in getattr(node, "contents", []):
            if isinstance(child, kind):
                found.append(child)
            walk(child)

    walk(sheet)
    return found


class PrintFigureTests(SimpleTestCase):
    def test_a_figure_is_drawn_at_the_width_asked_with_its_labels(self):
        sheet = pdf.drawing({**BASE, "curves": [{"path": [[0, 0], [10, 12]]}]}, 200)
        self.assertAlmostEqual(sheet.width, 200)
        words = [s.text for s in shapes_of(sheet, String)]
        self.assertIn("t (s)", words)
        self.assertIn("v (m/s)", words)
        self.assertEqual(len(shapes_of(sheet, PolyLine)), 1)

    def test_a_curve_leaving_the_grid_is_cut_at_its_edge(self):
        figure = parse({**BASE, "curves": [{"expr": "x^2"}]})
        frame = _Frame(figure)
        pieces = pdf._clipped([(frame.left - 50, frame.bottom + 40), (frame.right + 50, frame.top - 40)], frame)
        self.assertEqual(len(pieces), 1)
        for x, y in pieces[0]:
            self.assertTrue(frame.left - 1e-6 <= x <= frame.right + 1e-6 and frame.top - 1e-6 <= y <= frame.bottom + 1e-6)

    def test_a_curve_that_leaves_and_returns_is_drawn_in_two_pieces(self):
        figure = parse({**BASE, "curves": [{"expr": "x"}]})
        frame = _Frame(figure)
        run = [(frame.left + 10, frame.top + 10), (frame.left + 10, frame.top - 60), (frame.left + 40, frame.top - 60),
               (frame.left + 40, frame.top + 10)]
        self.assertEqual(len(pdf._clipped(run, frame)), 2)

    def test_a_curve_wholly_outside_is_not_drawn(self):
        figure = parse({**BASE, "curves": [{"expr": "x"}]})
        frame = _Frame(figure)
        self.assertEqual(pdf._clipped([(frame.left - 30, 0), (frame.left - 10, 5)], frame), [])

    def test_a_dashed_curve_and_points_are_drawn(self):
        sheet = pdf.drawing({**BASE, "curves": [{"path": [[0, 0], [10, 12]], "dashed": True}],
                             "points": [{"x": 5, "y": 6, "label": "A"}]}, 200)
        self.assertEqual(shapes_of(sheet, PolyLine)[0].strokeDashArray, [7, 4])
        self.assertIn("A", [s.text for s in shapes_of(sheet, String)])

    def test_a_description_that_cannot_be_drawn_is_refused(self):
        with self.assertRaises(Bad):
            pdf.drawing({**BASE, "curves": []}, 200)
