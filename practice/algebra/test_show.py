"""Exact numbers with a square root, and the canonical way of writing answers."""

from fractions import Fraction

from django.test import SimpleTestCase

from courses.maths import to_mathml
from practice.algebra import show
from practice.algebra.exact import Unsupported, to_rat
from practice.algebra.expression import parse
from practice.algebra.surd import Q2, to_q2, to_tree


def tree(text):
    return parse(text).tree


class SurdTests(SimpleTestCase):
    def test_arithmetic_stays_exact(self):
        root2 = Q2(0, 1, 2)
        self.assertEqual(root2 * root2, Q2(2, 0, 2))
        self.assertEqual(Q2(1, 1, 2) * Q2(1, -1, 2), Q2(-1, 0, 2))
        self.assertEqual(Q2(1, 1, 2) / Q2(1, -1, 2), Q2(-3, -2, 2))
        self.assertEqual((Q2(1, 1, 2) ** 2), Q2(3, 2, 2))

    def test_signs_are_exact_not_floating(self):
        self.assertEqual(Q2(3, -2, 2).sign(), 1)       # 3 - 2.83
        self.assertEqual(Q2(2, -1, 2).sign(), 1)
        self.assertEqual(Q2(1, -1, 2).sign(), -1)
        self.assertEqual(Q2(0, 0, 2).sign(), 0)

    def test_reading_exact_expressions(self):
        self.assertEqual(to_q2(tree("sqrt(8)")), Q2(0, 2, 2))
        self.assertEqual(to_q2(tree("(1+sqrt(2))*(1-sqrt(2))")), Q2(-1, 0, 2))
        self.assertEqual(to_q2(tree("1/(1+sqrt(2))")), Q2(-1, 1, 2))
        self.assertEqual(to_q2(tree("2^(-3)")), Q2(Fraction(1, 8), 0, 2))

    def test_fractional_powers_only_of_perfect_powers(self):
        self.assertEqual(to_q2(tree("(1000)^(2/3)")).a, 100)
        self.assertEqual(to_q2(tree("16^(3/4)")).a, 8)
        with self.assertRaises(Unsupported):
            to_q2(tree("10^(2/3)"))

    def test_what_cannot_be_exact_is_refused(self):
        for text in ("sqrt(2)*sqrt(3)", "sin(1)", "sqrt(1+sqrt(2))", "2^100000"):
            with self.subTest(text):
                with self.assertRaises((Unsupported, ValueError, OverflowError, RecursionError)):
                    to_q2(tree(text))

    def test_back_to_a_tree(self):
        self.assertEqual(show.value_latex(tree("sqrt(8)")), r"2\sqrt{2}")
        self.assertEqual(show.value_latex(tree("1/(1+sqrt(2))")), r"-1 + \sqrt{2}")
        self.assertEqual(show.value_latex(tree("6/4")), r"\frac{3}{2}")


class RootsTests(SimpleTestCase):
    def test_in_increasing_order(self):
        values = [Q2(5, 0, 2), Q2(-1, 0, 2), Q2(2, 0, 2)]
        self.assertEqual(show.roots_latex(values, "x"), r"x = -1 \text{ or } x = 2 \text{ or } x = 5")

    def test_a_conjugate_pair_is_one_fraction(self):
        text = show.roots_latex([Q2(1, 1, 5), Q2(1, -1, 5)], "x")
        self.assertEqual(text, r"x = 1 \pm \sqrt{5}")
        to_mathml(text)

    def test_a_repeated_root_is_given_once(self):
        self.assertEqual(show.roots_latex([Q2(3, 0, 2), Q2(3, 0, 2)], "x"), "x = 3")

    def test_nothing_is_an_error(self):
        with self.assertRaises(Unsupported):
            show.roots_latex([], "x")

    def test_lists_split_only_outside_brackets(self):
        self.assertEqual(show.split_list("1, f(2, 3), 4"), ["1", "f(2, 3)", "4"])


class CanonicalFormTests(SimpleTestCase):
    def latex_of(self, text, together=False):
        return show.expression_latex(tree(text), together)

    def test_polynomials_are_expanded_in_descending_powers(self):
        self.assertEqual(self.latex_of("(x+1)^2"), "x^{2} + 2x + 1")
        self.assertEqual(self.latex_of("1 + x^3 - 2*x"), "x^{3} - 2x + 1")

    def test_ratios_are_in_lowest_terms_with_a_factorised_denominator(self):
        self.assertEqual(self.latex_of("(x^2-4)/(x^2+7*x+10)"), r"\frac{x - 2}{x + 5}")
        self.assertEqual(self.latex_of("(x^2-1)/(x^2-2*x+1)"), r"\frac{x + 1}{x - 1}")
        self.assertEqual(self.latex_of("1/(x^2-1)"), r"\frac{1}{\left(x - 1\right)\left(x + 1\right)}")

    def test_a_constant_denominator_is_a_single_fraction(self):
        self.assertEqual(self.latex_of("(x-2)/5", True), r"\frac{x - 2}{5}")
        self.assertEqual(self.latex_of("x/2", True), r"\frac{x}{2}")
        self.assertEqual(self.latex_of("x/2 + 1", True), r"\frac{x + 2}{2}")

    def test_a_constant_denominator_is_split_unless_asked_for_together(self):
        self.assertEqual(self.latex_of("(x-2)/5"), r"\frac{1}{5}x - \frac{2}{5}")

    def test_a_single_negative_term_puts_its_sign_in_front(self):
        self.assertEqual(self.latex_of("-3/(x+1)"), r"-\frac{3}{x + 1}")

    def test_variable_free_values_are_exact(self):
        self.assertEqual(self.latex_of("2^(-2)"), r"\frac{1}{4}")

    def test_what_has_no_canonical_form_is_written_as_given(self):
        self.assertEqual(self.latex_of("2*sin(x) + 1"), r"2\sin\left(x\right) + 1")

    def test_every_form_converts_to_mathml(self):
        for text in ("(x+1)^2", "(x^2-4)/(x^2+7*x+10)", "x/2 + 1", "-3/(x+1)", "sqrt(8)", "exp(2*x)*cos(x)"):
            with self.subTest(text):
                to_mathml(self.latex_of(text))

    def test_substitution(self):
        self.assertEqual(show.as_written(show.substitute(tree("a*x + b"), {"a": Fraction(3), "b": Fraction(-2)})), "3x - 2")
        self.assertEqual(show.as_written(show.substitute(tree("a*x"), {"a": Fraction(1)})), "x")
