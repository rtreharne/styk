"""Whether two expressions are the same function: exactly where possible, at many points otherwise."""

import math
import random

from django.test import SimpleTestCase

from practice.algebra.evaluate import Undefined, close, equivalent, exactly, number_of, numerically, value
from practice.algebra.expression import parse


def same(a, b):
    return equivalent(parse(a).tree, parse(b).tree)


class EquivalenceTests(SimpleTestCase):
    def test_ratios_of_polynomials_are_compared_exactly(self):
        self.assertTrue(same("(x+3)^2", "x^2+6x+9"))
        self.assertFalse(same("(x+3)^2", "x^2+9"))
        self.assertTrue(same("(x^2-1)/(x-1)", "x+1"))
        self.assertTrue(same("1/x+1/(x+1)", "(2x+1)/(x(x+1))"))
        self.assertFalse(same("(x+1)^2", "x^2+2x+1.0000001"))
        self.assertTrue(same("0.1x+0.2x", "0.3x"))

    def test_the_exact_route_is_used_where_it_can_be(self):
        self.assertIs(exactly(parse("(x+1)^2").tree, parse("x^2+2x+1").tree), True)
        self.assertIsNone(exactly(parse("sin(x)").tree, parse("sin(x)").tree))

    def test_functions_are_compared_at_many_points(self):
        self.assertTrue(same("sin(2x)", "2sin(x)cos(x)"))
        self.assertTrue(same("cos(2x)", "1-2sin^2(x)"))
        self.assertTrue(same("e^(x+1)", "e*e^x"))
        self.assertTrue(same("ln(x*e^y)", "ln(x)+y"))
        self.assertFalse(same("ln(x*y)", "ln(x)+ln(y)"))
        self.assertTrue(same("sqrt(x^2)", "abs(x)"))
        self.assertFalse(same("sqrt(x^2)", "x"))
        self.assertFalse(same("sin(2x)", "2sin(x)"))
        self.assertFalse(same("e^(2x)", "2e^x"))

    def test_the_two_must_be_defined_in_the_same_places(self):
        self.assertFalse(same("2ln(x)", "ln(x^2)"))
        self.assertFalse(same("sqrt(x)sqrt(x)", "x"))
        self.assertTrue(same("sqrt(x)sqrt(x)", "abs(x)") is False)
        self.assertTrue(same("ln(x^2)", "2ln(abs(x))"))

    def test_numbers(self):
        self.assertTrue(same("sqrt(12)", "2sqrt(3)"))
        self.assertTrue(same("(1+sqrt(5))/2", "0.5+sqrt(5)/2"))
        self.assertFalse(same("sqrt(12)", "3sqrt(2)"))
        self.assertTrue(same("pi/6", "0.523598775598"))
        self.assertFalse(same("pi/6", "0.5236"))
        self.assertTrue(same("ln(8)", "3ln(2)"))

    def test_different_variables_are_different(self):
        self.assertFalse(same("x+1", "y+1"))
        self.assertFalse(same("x", "x+y"))
        self.assertTrue(same("x+y-y", "x"))

    def test_nothing_defined_anywhere_is_not_equal_to_itself(self):
        # There is nothing to compare, and a key like this would be a fault in a question.
        self.assertFalse(same("sqrt(-1-x^2)", "sqrt(-1-x^2)"))
        self.assertFalse(same("1/0", "1/0"))

    def test_it_is_deterministic(self):
        for _ in range(3):
            self.assertTrue(same("sin(x)^2+cos(x)^2", "1"))
            self.assertFalse(same("sin(x)^2+cos(x)^2", "1.000001"))

    def test_random_identities_hold_and_changed_ones_do_not(self):
        rng = random.Random(3)
        for _ in range(40):
            a, b = rng.randint(1, 9), rng.randint(1, 9)
            self.assertTrue(same(f"({a}x+{b})^2", f"{a * a}x^2+{2 * a * b}x+{b * b}"))
            self.assertFalse(same(f"({a}x+{b})^2", f"{a * a}x^2+{2 * a * b + 1}x+{b * b}"))
            self.assertTrue(same(f"sin({a}x)cos({b}x)", f"(sin({a + b}x)+sin({a - b}x))/2"))


class ValueTests(SimpleTestCase):
    def test_where_there_is_no_real_value_it_says_so(self):
        for text in ("1/0", "sqrt(-1)", "ln(0)", "ln(-2)", "(-8)^(1/3)", "0^0", "0^-1", "arcsin(2)", "10^400", "tan(pi/2)",
                     "x", "exp(1000)", "10^300*10^300"):
            with self.subTest(text), self.assertRaises(Undefined):
                value(parse(text).tree, {})

    def test_deep_trees_do_not_crash(self):
        deep = ("n", 1)
        from fractions import Fraction
        deep = ("n", Fraction(1))
        for _ in range(3000):
            deep = ("add", deep, ("n", Fraction(1)))
        with self.assertRaises(Undefined):
            value(deep, {})

    def test_numbers_of_constant_expressions(self):
        self.assertAlmostEqual(number_of(parse("2pi").tree), 2 * math.pi)
        self.assertIsNone(number_of(parse("x").tree))
        self.assertIsNone(number_of(parse("1/0").tree))

    def test_close(self):
        self.assertTrue(close(1e9, 1e9 + 0.5))
        self.assertFalse(close(1.0, 1.001))
        self.assertTrue(close(0.0, 1e-12))
