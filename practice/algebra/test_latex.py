"""Everything printed must be LaTeX that STYK can show, and polynomials must come out in one fixed form."""

import random
from fractions import Fraction

from django.test import SimpleTestCase

from courses.maths import to_mathml
from practice.algebra import calculus, exact
from practice.algebra.expression import parse
from practice.algebra.latex import latex, number_latex, poly_latex
from practice.algebra.test_calculus import FUNCTIONS


def shows(text):
    return latex(parse(text).tree)


class PrintingTests(SimpleTestCase):
    def test_typical_lines(self):
        cases = {
            "(x+3)^2": r"\left(x + 3\right)^{2}", "3x^2-2x+1": "3x^{2} - 2x + 1", "1/2x": r"\frac{1}{2}x",
            "sqrt(x)/(x+1)": r"\frac{\sqrt{x}}{x + 1}", "e^(2x)": "e^{2x}", "x^-2": "x^{-2}", "2(3+4)": r"2\left(3 + 4\right)",
            "-x^2": "-x^{2}", "2^3^2": "2^{3^{2}}", "sin^2(x)": r"\sin^{2}\left(x\right)", "2*3": r"2 \times 3",
            "x*3": r"x \times 3", "2pi": r"2\pi", "(x+1)(x-1)": r"\left(x + 1\right)\left(x - 1\right)",
            "x-(y-z)": r"x - \left(y - z\right)", "x/(y/z)": r"\frac{x}{\frac{y}{z}}", "(-2)^2": r"\left(-2\right)^{2}",
            "(1/2)^2": r"\left(\frac{1}{2}\right)^{2}", "2*(1/2)": r"2 \times \frac{1}{2}", "abs(x-1)": r"\left|x - 1\right|",
        }
        for text, wanted in cases.items():
            self.assertEqual(shows(text), wanted, text)

    def test_a_polynomial_is_always_in_descending_powers(self):
        for text, wanted in {
            "1+x+x^2": "x^{2} + x + 1", "5-x^3": "-x^{3} + 5", "(x+3)^2-(x-1)(x+2)": "5x + 11", "0": "0",
            "x^2/2-x/3": r"\frac{1}{2}x^{2} - \frac{1}{3}x", "y+x+x*y": "xy + x + y", "-2": "-2", "x-x": "0",
            "a^2-b^2": "a^{2} - b^{2}",
        }.items():
            self.assertEqual(poly_latex(exact.to_poly(parse(text).tree)), wanted, text)

    def test_equal_polynomials_print_alike_whatever_they_were_written_as(self):
        self.assertEqual(poly_latex(exact.to_poly(parse("(x+3)^2").tree)), poly_latex(exact.to_poly(parse("9+6x+x^2").tree)))

    def test_numbers(self):
        self.assertEqual(number_latex(Fraction(3)), "3")
        self.assertEqual(number_latex(Fraction(-3, 4)), r"-\frac{3}{4}")


class ConversionTests(SimpleTestCase):
    """The printer must never produce something courses.maths refuses."""

    def check(self, text):
        to_mathml(text, False)

    def test_every_line_here_converts(self):
        for text in FUNCTIONS + ["(x+3)^2", "sin^2(x)+cos^2(x)", "x/(y/z)", "abs(x-1)", "2*3", "x*3", "1/2x", "e^(x^2)", "pi*x",
                                 "sqrt(x+sqrt(x))", "log(x)", "arcsin(x)", "x^-2", "-x", "2^3^2", "(1/2)^x"]:
            with self.subTest(text):
                self.check(shows(text))

    def test_derivatives_convert(self):
        for text in FUNCTIONS:
            with self.subTest(text):
                self.check(latex(calculus.derivative(parse(text).tree, "x")))

    def test_polynomials_convert(self):
        for text in ("(x+3)^2", "(a+b)^4", "x^2/2-x/3+1/7", "-x^3+5", "0", "xy+x+y"):
            self.check(poly_latex(exact.to_poly(parse(text).tree)))

    def test_random_trees_convert(self):
        rng = random.Random(9)
        atoms = ["x", "y", "2", "3", "1/2", "0.25", "pi", "e"]
        for _ in range(300):
            parts = [rng.choice(atoms)]
            for _ in range(rng.randint(1, 4)):
                parts.append(rng.choice(["+", "-", "*", "/", "^"]))
                parts.append(rng.choice(atoms + ["(x+1)", "sin(x)", "sqrt(x)", "(2-y)", "ln(x)"]))
            line = "".join(parts)
            try:
                tree = parse(line).tree
            except Exception:
                continue
            with self.subTest(line):
                self.check(latex(tree))
                self.check(latex(calculus.simplify(tree)))


class ExponentialTests(SimpleTestCase):
    def test_exp_is_written_as_a_power_of_e(self):
        self.assertEqual(latex(parse("5*exp(2*x)").tree), "5e^{2x}")
        self.assertEqual(latex(parse("exp(x)^2").tree), r"\left(e^{x}\right)^{2}")
        self.assertEqual(latex(parse("exp(x)*sin(x)").tree), r"e^{x}\sin\left(x\right)")
