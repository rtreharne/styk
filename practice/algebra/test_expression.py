"""Reading algebra: the conventions, the refusals, and that nothing typed can do anything but be read."""

import time
from fractions import Fraction

from django.test import SimpleTestCase

from practice.algebra import expression
from practice.algebra.evaluate import value
from practice.algebra.expression import ParseError, parse, parse_equation


def at(text, **env):
    return value(parse(text).tree, {k: float(v) for k, v in env.items()})


class ReadingTests(SimpleTestCase):
    def test_the_usual_conventions(self):
        cases = {
            "2+3*4": 14, "(2+3)*4": 20, "2^3^2": 512, "-2^2": -4, "2*-3": -6, "3--2": 5, "10/4": 2.5,
            "2(3+4)": 14, "(1+2)(3+4)": 21, "1/2*8": 4, "8/2/2": 2, "2^-1": 0.5, "+5": 5, "0.5+.25": 0.75,
        }
        for text, wanted in cases.items():
            self.assertAlmostEqual(at(text), wanted, msg=text)

    def test_implicit_multiplication_with_variables(self):
        self.assertEqual(at("3x^2", x=2), 12)
        self.assertEqual(at("2xy", x=3, y=5), 30)
        self.assertEqual(at("x(x+1)", x=3), 12)
        self.assertEqual(at("(x+1)(x-1)", x=3), 8)
        self.assertEqual(at("x^2y", x=3, y=2), 18)

    def test_one_over_two_x_is_x_over_two(self):
        # Multiplication and division go left to right: the preview shows students this reading.
        self.assertEqual(at("1/2x", x=6), 3)
        self.assertEqual(at("1/(2x)", x=6), 1 / 12)

    def test_functions_and_constants(self):
        self.assertAlmostEqual(at("sin(pi/2)"), 1)
        self.assertAlmostEqual(at("ln(e)"), 1)
        self.assertAlmostEqual(at("e^(2x)", x=1), 7.38905609893065)
        self.assertAlmostEqual(at("sqrt(16)"), 4)
        self.assertAlmostEqual(at("sqrt 9"), 3)
        self.assertAlmostEqual(at("2sqrt2"), 2 * 2**0.5)
        self.assertAlmostEqual(at("log(1000)"), 3)
        self.assertAlmostEqual(at("arctan(1)"), 0.7853981633974483)
        self.assertAlmostEqual(at("atan(1)"), 0.7853981633974483)

    def test_a_power_of_a_trig_function_reads_as_usual(self):
        self.assertAlmostEqual(at("sin^2(x)", x=0.7), 0.7 and (__import__("math").sin(0.7)) ** 2)
        self.assertAlmostEqual(at("sin^2(x)+cos^2(x)", x=1.3), 1)

    def test_a_phone_may_capitalise_a_function(self):
        self.assertAlmostEqual(at("Sin(0)"), 0)
        self.assertAlmostEqual(at("COS(0)"), 1)
        self.assertAlmostEqual(at("2Pi"), 6.283185307179586)

    def test_symbols_a_keyboard_gives(self):
        self.assertEqual(at("x²+3x³", x=2), 28)
        self.assertEqual(at("2×3÷4"), 1.5)
        self.assertEqual(at("5−2"), 3)
        self.assertEqual(at("x⁻¹", x=4), 0.25)
        self.assertEqual(at("[1+2]{3}"), 9)
        self.assertAlmostEqual(at("√16"), 4)
        self.assertAlmostEqual(at("2π"), 6.283185307179586)

    def test_decimals_are_exact_and_remembered(self):
        parsed = parse("0.1+0.2")
        self.assertTrue(parsed.has_decimal)
        self.assertEqual(parsed.literals, ["0.1", "0.2"])
        self.assertEqual(parsed.tree[1][1] + parsed.tree[2][1], Fraction(3, 10))
        self.assertFalse(parse("1/2").has_decimal)

    def test_an_equation_has_two_sides(self):
        left, right = parse_equation("y = 2x + 1")
        self.assertEqual(value(left.tree, {"y": 5.0}), 5)
        self.assertEqual(value(right.tree, {"x": 2.0}), 5)
        for bad in ("y", "y=2x=1", "="):
            with self.assertRaises(ParseError):
                parse_equation(bad)


class RefusalTests(SimpleTestCase):
    def refused(self, *lines):
        for line in lines:
            with self.subTest(line):
                with self.assertRaises(ParseError):
                    parse(line)

    def test_incomplete_or_wrong(self):
        self.refused("", "   ", "(", ")", "()", "(1+2", "1+2)", "1+", "*3", "1**2", "2 3", "x2", "(x+1)3", "x^", "1..2", ".",
                     "sin", "sin x", "sin()", "sin^x(2)", "sin^(2)", "2^", "sqrt()")

    def test_characters_that_are_not_algebra(self):
        self.refused("x=1", "5%", "3!", "x,y", "a;b", "x$", r"\frac{1}{2}", "x_1", "x.y", "<x>", "|x|", "x#")

    def test_code_is_just_text_that_cannot_be_read(self):
        self.refused("__import__('os').system('id')", "x.__class__", "().__class__.__bases__", "lambda: 1",
                     "open('/etc/passwd')", "1; import os", "x:y", "x\ny=1", "x\0")

    def test_a_phrase_of_words_is_only_ever_a_product_of_letters(self):
        # "x for x in y" has no meaning as code here: it is x times f times o times r..., and nothing is looked up.
        allowed = {"n", "v", "c", "neg", "add", "sub", "mul", "div", "pow", "fn"}
        for line in ("[x for x in y]", "x if y else z", "print x", "exec"):
            with self.subTest(line):
                try:
                    tree = parse(line).tree
                except ParseError:
                    continue
                self.assertLessEqual({n[0] for n in expression.walk(tree)}, allowed)
                self.assertTrue(all(len(name) == 1 for name in expression.variables(tree)))

    def test_words_are_only_ever_functions_constants_or_single_letters(self):
        # "import" reads as i*m*p*o*r*t: harmless, not a name that is looked up.
        tree = parse("import").tree
        self.assertEqual(expression.variables(tree), set("imporT".lower()) - {"e"} | set())
        self.assertEqual(at("abc", a=2, b=3, c=4), 24)


class LimitsTests(SimpleTestCase):
    def test_length_tokens_nodes_depth_and_digits_are_capped(self):
        self.refused_long("1+" * 150 + "1")
        self.refused_long("x" * 201)
        self.refused_long("(" * 40 + "1" + ")" * 40)
        self.refused_long("-" * 60 + "1")
        self.refused_long("2^" * 40 + "2")
        self.refused_long("1" * 20)
        self.refused_long("sin(" * 30 + "x" + ")" * 30)

    def refused_long(self, text):
        with self.assertRaises(ParseError):
            parse(text)

    def test_the_largest_allowed_line_is_quick(self):
        start = time.perf_counter()
        for text in ("x+" * 99 + "x", "(" * 20 + "x" + ")" * 20, "x^" * 20 + "2"):
            try:
                parse(text)
            except ParseError:
                pass
        self.assertLess(time.perf_counter() - start, 0.5)

    def test_an_error_never_quotes_more_than_one_character(self):
        for text in ("x$yyyyyyyyyyyy", "5%secretsecret"):
            with self.assertRaises(ParseError) as caught:
                parse(text)
            self.assertNotIn("secret", str(caught.exception))
