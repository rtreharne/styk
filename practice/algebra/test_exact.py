"""Exact arithmetic: polynomials, ratios, factoring and solving."""

import random
from fractions import Fraction

from django.test import SimpleTestCase

from practice.algebra import exact
from practice.algebra.exact import NotRational, Poly, TooBig, Unsupported
from practice.algebra.expression import parse

F = Fraction


def poly(text):
    return exact.to_poly(parse(text).tree)


def coeffs(text, name="x"):
    return exact.coefficients(poly(text), name)


class PolynomialTests(SimpleTestCase):
    def test_expanding(self):
        self.assertEqual(poly("(x+3)^2"), poly("x^2+6x+9"))
        self.assertEqual(poly("(x+1)(x-1)"), poly("x^2-1"))
        self.assertEqual(poly("(a+b)^3"), poly("a^3+3a^2b+3ab^2+b^3"))
        self.assertEqual(poly("(x-2)(x+3)-(x^2+x)"), poly("-6"))

    def test_fractions_stay_exact(self):
        self.assertEqual(poly("x/3+x/6"), poly("x/2"))
        self.assertEqual(poly("0.1x+0.2x"), poly("0.3x"))
        self.assertEqual(exact.to_poly(parse("1/3+1/6").tree).constant(), F(1, 2))

    def test_a_ratio_is_not_a_polynomial_but_is_rational(self):
        with self.assertRaises(NotRational):
            poly("1/x")
        self.assertTrue(exact.to_rat(parse("(x^2-1)/(x-1)").tree).same_as(exact.to_rat(parse("x+1").tree)))
        self.assertFalse(exact.to_rat(parse("1/x").tree).same_as(exact.to_rat(parse("1/(x+1)").tree)))
        self.assertTrue(exact.to_rat(parse("1/x+1/y").tree).same_as(exact.to_rat(parse("(x+y)/(xy)").tree)))
        self.assertTrue(exact.to_rat(parse("x^-2").tree).same_as(exact.to_rat(parse("1/x^2").tree)))

    def test_not_rational_things_are_refused_not_guessed(self):
        for text in ("sin(x)", "sqrt(x)", "2^x", "x^(1/2)", "x^y", "e", "ln(2)", "pi*x", "1/(x-x)", "x^31"):
            with self.subTest(text), self.assertRaises((NotRational, TooBig)):
                exact.to_rat(parse(text).tree)

    def test_work_that_would_be_huge_is_refused(self):
        with self.assertRaises(TooBig):
            exact.to_rat(parse("(1+a+b+c+d+f+g+h)^30").tree)
        with self.assertRaises(TooBig):
            poly("((x+1)^30)^3")

    def test_expansion_matches_evaluation_at_random_points(self):
        rng = random.Random(1)
        text = "(2x-3)(x+4)^2-(x-1)^3+5"
        p = poly(text)
        for _ in range(20):
            x = F(rng.randint(-9, 9), rng.randint(1, 5))
            direct = (2 * x - 3) * (x + 4) ** 2 - (x - 1) ** 3 + 5
            self.assertEqual(sum(c * x ** dict(m).get("x", 0) for m, c in p.t.items()), direct)


class FactoringTests(SimpleTestCase):
    def factored(self, text):
        return exact.factorise(coeffs(text))

    def rebuilt(self, text):
        found = self.factored(text)
        out = exact.from_coefficients([found.content], "x")
        for factor, times in found.factors:
            out = out.mul(exact.from_coefficients(factor, "x").pow(times))
        return out

    def test_it_rebuilds_what_it_factors(self):
        for text in ("x^2+5x+6", "2x^2-x-3", "x^3-x", "6x^2+x-1", "x^4-1", "-3x^2+12", "x^2+1", "x^3-2", "(x-1)^3(x+2)",
                     "4x^2-9", "x^2/2-2", "x^3+x^2-4x-4", "x^5-x"):
            with self.subTest(text):
                self.assertEqual(self.rebuilt(text), poly(text))

    def test_the_pieces(self):
        found = self.factored("2x^2-x-3")
        self.assertEqual(found.content, 1)
        self.assertEqual(sorted(f for f, _ in found.factors), [[F(-3), F(2)], [F(1), F(1)]])
        self.assertTrue(found.complete)
        cube = self.factored("(x-1)^3(x+2)")
        self.assertEqual({tuple(f): m for f, m in cube.factors}, {(F(-1), F(1)): 3, (F(2), F(1)): 1})
        self.assertEqual(self.factored("-3x^2+12").content, -3)

    def test_irreducibles_stay_whole(self):
        for text in ("x^2+1", "x^2-2", "x^3-2", "x^2+x+1"):
            found = self.factored(text)
            self.assertEqual(len(found.factors), 1)
            self.assertTrue(found.complete)

    def test_what_it_cannot_decide_says_so(self):
        # x^4+4 = (x^2+2x+2)(x^2-2x+2) has no rational root: not found, and not claimed irreducible.
        self.assertFalse(self.factored("x^4+4").complete)
        self.assertIsNone(exact.is_irreducible(coeffs("x^4+4")))

    def test_irreducible_test(self):
        self.assertTrue(exact.is_irreducible(coeffs("x+3")))
        self.assertTrue(exact.is_irreducible(coeffs("x^2+x+1")))
        self.assertFalse(exact.is_irreducible(coeffs("x^2+5x+6")))
        self.assertFalse(exact.is_irreducible(coeffs("x^3-x")))

    def test_division_and_gcd(self):
        quotient, remainder = exact.divide(coeffs("x^3-6x^2+11x-6"), coeffs("x-1"))
        self.assertEqual((quotient, remainder), (coeffs("x^2-5x+6"), []))
        self.assertEqual(exact.divide(coeffs("x^2+1"), coeffs("x-1"))[1], [F(2)])
        self.assertEqual(exact.gcd(coeffs("x^2-1"), coeffs("x^2+2x+1")), coeffs("x+1"))
        self.assertEqual(exact.gcd(coeffs("x^2+1"), coeffs("x-1")), [F(1)])
        with self.assertRaises(ZeroDivisionError):
            exact.divide([F(1)], [])

    def test_primitive(self):
        self.assertEqual(exact.primitive([F(2), F(4)]), (F(2), [F(1), F(2)]))
        self.assertEqual(exact.primitive([F(1, 2), F(-3, 2)]), (F(-1, 2), [F(-1), F(3)]))


class SolvingTests(SimpleTestCase):
    def roots(self, text):
        return exact.solve(poly(text), "x")

    def test_rational_roots(self):
        self.assertEqual(self.roots("x^2-5x+6"), [exact.Surd(F(2)), exact.Surd(F(3))])
        self.assertEqual(self.roots("2x^2-5x-3"), [exact.Surd(F(-1, 2)), exact.Surd(F(3))])
        self.assertEqual(self.roots("(x-1)^2"), [exact.Surd(F(1))])
        self.assertEqual(self.roots("x^3-x"), [exact.Surd(F(-1)), exact.Surd(F(0)), exact.Surd(F(1))])

    def test_surd_roots(self):
        self.assertEqual(self.roots("x^2-2x-1"), [exact.Surd(F(1), F(-1), 2), exact.Surd(F(1), F(1), 2)])
        self.assertEqual(self.roots("x^2-8"), [exact.Surd(F(0), F(-2), 2), exact.Surd(F(0), F(2), 2)])
        self.assertEqual(self.roots("-x^2+2x+1"), [exact.Surd(F(1), F(-1), 2), exact.Surd(F(1), F(1), 2)])
        self.assertEqual(self.roots("3x^2-x-1"), [exact.Surd(F(1, 6), F(-1, 6), 13), exact.Surd(F(1, 6), F(1, 6), 13)])

    def test_no_real_roots(self):
        self.assertEqual(self.roots("x^2+1"), [])

    def test_every_root_really_is_one(self):
        rng = random.Random(5)
        for _ in range(60):
            a, b, c = rng.randint(-9, 9) or 1, rng.randint(-9, 9), rng.randint(-9, 9)
            for root in exact.quadratic_roots(a, b, c):
                x = exact.surd_value(root)
                self.assertAlmostEqual(a * x * x + b * x + c, 0, places=8)

    def test_what_it_cannot_solve_is_refused(self):
        with self.assertRaises(Unsupported):
            self.roots("x^3-2")
        with self.assertRaises(Unsupported):
            exact.solve(poly("x+y"), "x")
        with self.assertRaises(Unsupported):
            exact.solve(Poly(), "x")

    def test_square_splitting(self):
        self.assertEqual(exact.sqrt_of(8), (F(2), 2))
        self.assertEqual(exact.sqrt_of(F(9, 4)), (F(3, 2), 1))
        self.assertEqual(exact.sqrt_of(F(1, 2)), (F(1, 2), 2))
        self.assertEqual(exact.sqrt_of(0), (F(0), 1))
        with self.assertRaises(ValueError):
            exact.sqrt_of(-1)
