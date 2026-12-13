"""Differentiating and integrating, checked against numbers, and the tidying that must never change a value."""

import random
from fractions import Fraction

from django.test import SimpleTestCase

from practice.algebra import calculus, exact
from practice.algebra.evaluate import Undefined, equivalent, value
from practice.algebra.expression import parse

FUNCTIONS = [
    "x^3-2x+1", "5", "x", "1/x", "1/x^2", "(2x+1)/(x-3)", "sqrt(x)", "x*sqrt(x+1)", "(x^2+1)^3", "x^(1/3)",
    "sin(x)", "cos(3x)", "tan(x)", "sin(x)cos(x)", "sin^2(x)", "e^(2x)", "x*e^x", "ln(x)", "ln(x^2+1)", "log(x)",
    "2^x", "x^x", "arcsin(x/4)", "arccos(x/4)", "arctan(2x)", "x^2*ln(x)", "e^(x^2)", "sin(x)/x", "x^2/(x^2+1)",
    "sqrt(x^2+1)", "(sin(x)+2)^3", "ln(sin(x)+2)",
]


def numeric_derivative(tree, x, h=1e-6):
    return (value(tree, {"x": x + h}) - value(tree, {"x": x - h})) / (2 * h)


class DerivativeTests(SimpleTestCase):
    def test_against_the_slope_at_many_points(self):
        rng = random.Random(11)
        for text in FUNCTIONS:
            tree = parse(text).tree
            derived = calculus.derivative(tree, "x")
            checked = 0
            for _ in range(60):
                x = rng.uniform(0.3, 3.5)
                try:
                    wanted = numeric_derivative(tree, x)
                    got = value(derived, {"x": x})
                except Undefined:
                    continue
                self.assertAlmostEqual(got, wanted, delta=1e-4 * max(1, abs(wanted)), msg=f"{text} at {x}")
                checked += 1
            self.assertGreater(checked, 10, text)

    def test_what_is_exact(self):
        def d(text):
            return exact.to_poly(calculus.derivative(parse(text).tree, "x"))

        self.assertEqual(d("x^3-2x+1"), exact.to_poly(parse("3x^2-2").tree))
        self.assertEqual(d("(x+1)^5"), exact.to_poly(parse("5(x+1)^4").tree))
        self.assertEqual(d("7"), exact.Poly())
        self.assertEqual(d("3x^2y"), exact.to_poly(parse("6xy").tree))

    def test_partial_derivatives_treat_the_other_letters_as_constants(self):
        tree = calculus.derivative(parse("x^2y+3y").tree, "y")
        self.assertTrue(equivalent(tree, parse("x^2+3").tree))

    def test_what_cannot_be_differentiated_is_refused(self):
        with self.assertRaises(calculus.CannotDifferentiate):
            calculus.diff(parse("abs(x)").tree, "x")

    def test_the_second_derivative(self):
        twice = calculus.derivative(calculus.derivative(parse("x^4-3x^2").tree, "x"), "x")
        self.assertTrue(equivalent(twice, parse("12x^2-6").tree))


class TidyingTests(SimpleTestCase):
    def test_it_never_changes_a_value(self):
        rng = random.Random(2)
        for text in FUNCTIONS + ["0*x+1*x^1+x^0", "-(-x)", "2(3x)", "x*3", "0/x+x/1", "ln(e)+sin(0)+cos(0)+exp(0)", "sqrt(4)x+sqrt(9/4)"]:
            tree = parse(text).tree
            tidy = calculus.simplify(calculus.diff(tree, "x"))
            raw = calculus.diff(tree, "x")
            for _ in range(15):
                x = rng.uniform(0.3, 3.0)
                try:
                    a = value(raw, {"x": x})
                except Undefined:
                    continue
                self.assertAlmostEqual(value(tidy, {"x": x}), a, delta=1e-9 * max(1, abs(a)), msg=text)

    def test_it_does_tidy(self):
        self.assertEqual(calculus.simplify(parse("0*x+1*x^1+x^0").tree), ("add", ("v", "x"), ("n", Fraction(1))))
        self.assertEqual(calculus.simplify(parse("2(3x)").tree), ("mul", ("n", Fraction(6)), ("v", "x")))
        self.assertEqual(calculus.simplify(parse("ln(e)").tree), ("n", Fraction(1)))
        self.assertEqual(calculus.simplify(parse("sqrt(9/4)").tree), ("n", Fraction(3, 2)))

    def test_it_does_not_divide_by_zero_while_tidying(self):
        for text in ("0/0", "1/0", "x/0"):
            calculus.simplify(parse(text).tree)


class IntegrationTests(SimpleTestCase):
    def test_integrating_a_polynomial(self):
        poly = exact.to_poly(parse("3x^2-4x+5").tree)
        self.assertEqual(calculus.integrate_poly(poly, "x"), exact.to_poly(parse("x^3-2x^2+5x").tree))
        self.assertEqual(calculus.integrate_poly(exact.to_poly(parse("x/2").tree), "x"), exact.to_poly(parse("x^2/4").tree))

    def test_a_polynomial_in_two_letters_is_refused(self):
        with self.assertRaises(exact.Unsupported):
            calculus.integrate_poly(exact.to_poly(parse("xy").tree), "x")

    def test_an_antiderivative_is_verified_by_differentiating(self):
        good = [("2x+3", "x^2+3x+c"), ("cos(x)", "sin(x)"), ("1/x", "ln(x)+c"), ("e^(2x)", "e^(2x)/2"),
                ("2x*e^(x^2)", "e^(x^2)"), ("x*cos(x)", "x*sin(x)+cos(x)"), ("1/(1+x^2)", "arctan(x)")]
        for integrand, answer in good:
            with self.subTest(integrand):
                self.assertTrue(calculus.is_antiderivative(parse(answer).tree, parse(integrand).tree, "x"))
        bad = [("2x+3", "x^2+3"), ("cos(x)", "-sin(x)"), ("e^(2x)", "e^(2x)"), ("x*cos(x)", "x*sin(x)"), ("1/x", "1/x")]
        for integrand, answer in bad:
            with self.subTest(integrand):
                self.assertFalse(calculus.is_antiderivative(parse(answer).tree, parse(integrand).tree, "x"))
