"""Algebra templates: the key comes from code, the options are all different and written alike, and a
template whose own answer is wrong is rejected."""

import copy
import re
import xml.etree.ElementTree as ET

from django.test import SimpleTestCase

from courses.maths import to_mathml
from practice.algebra import template
from practice.algebra.evaluate import equivalent
from practice.algebra.expression import parse
from practice.algebra.template import Bad


def param(name, low, high):
    return {"name": name, "low": low, "high": high}


def make(relation, stem, solution, slots, parameters, mistakes=(), constraints=(), equivalents=(), variable="x"):
    return {
        "engine": "algebra", "relation": relation, "variable": variable, "stem": stem, "solution": solution,
        "parameters": parameters, "constraints": list(constraints),
        "slots": [{"name": n, "expression": e} for n, e in slots.items()],
        "mistakes": [{"why": w, "expression": e} for w, e in mistakes], "equivalents": list(equivalents),
    }


EXPAND = make(
    "expand", "Expand and simplify [[given]].", "Expanding the bracket gives [[answer]].",
    {"given": "(a*x + b)^2", "answer": "a^2*x^2 + 2*a*b*x + b^2"}, [param("a", 1, 6), param("b", 1, 6)],
    [("Squares each term but forgets the middle term.", "a^2*x^2 + b^2"),
     ("Writes the middle term without the 2.", "a^2*x^2 + a*b*x + b^2"),
     ("Squares the first term wrongly.", "a*x^2 + 2*a*b*x + b^2")])
FACTORISE = make(
    "factorise", "Factorise fully [[given]].", "The factors are [[answer]].",
    {"given": "x^2 + (a+b)*x + a*b", "answer": "(x+a)*(x+b)"}, [param("a", 1, 7), param("b", 1, 7)],
    [("Gets both signs wrong.", "(x-a)*(x-b)"), ("Gets one sign wrong.", "(x+a)*(x-b)")], ["a != b"])
SIMPLIFY = make(
    "simplify", "Simplify [[given]].", "Cancel the common factor to get [[answer]].",
    {"given": "(x^2 - a^2)/(x^2 + (a+b)*x + a*b)", "answer": "(x-a)/(x+b)"}, [param("a", 1, 5), param("b", 1, 5)],
    [("Cancels the squares as if they were factors.", "(x-a)/b"), ("Cancels the $x$ terms.", "(x+a)/(x+b)")], ["a != b"])
DERIVATIVE = make(
    "derivative", "Differentiate $y = [[given]]$ with respect to $x$.", "Differentiating each term gives [[answer]].",
    {"given": "a*x^3 + b*sin(x)", "answer": "3*a*x^2 + b*cos(x)"}, [param("a", 1, 6), param("b", 2, 6)],
    [("Differentiates sin as -cos.", "3*a*x^2 - b*cos(x)"), ("Forgets to lower the power.", "a*x^2 + b*cos(x)")])
DERIVATIVE_AT = make(
    "derivative_at", "Find the gradient of $y = [[given]]$ at $x = [[at]]$.", "Differentiate, then substitute the value of $x$.",
    {"given": "a*x^2 + b*x", "at": "c", "answer": "2*a*c + b"}, [param("a", 1, 5), param("b", 1, 9), param("c", 1, 4)],
    [("Forgets to substitute.", "2*a + b"), ("Does not differentiate.", "a*c^2 + b*c")])
INTEGRAL = make(
    "integral", "Find $\\int [[given]]\\,\\mathrm{d}x$.", "Raise each power by one and divide by it to get [[answer]].",
    {"given": "a*x^2 + b", "answer": "a*x^3/3 + b*x"}, [param("a", 2, 9), param("b", 1, 9)],
    [("Differentiates instead.", "2*a*x"), ("Forgets to divide.", "a*x^3 + b*x")])
DEFINITE = make(
    "definite_integral", "Evaluate $\\int_{[[lower]]}^{[[upper]]} [[given]]\\,\\mathrm{d}x$.", "The value is [[answer]].",
    {"given": "a*x^2", "lower": "0", "upper": "b", "answer": "a*b^3/3"}, [param("a", 1, 6), param("b", 2, 5)],
    [("Forgets to divide.", "a*b^3"), ("Divides by the old power.", "a*b^3/2")])
ROOTS = make(
    "roots", "Solve [[given]].", "The solutions are [[answer]].",
    {"given": "x^2 - (a+b)*x + a*b = 0", "answer": "a, b"}, [param("a", 1, 7), param("b", 1, 7)],
    [("Has the signs the wrong way round.", "-a, -b"), ("Gives only one solution.", "a")], ["a != b"])
COEFFICIENT = make(
    "coefficient", "Find the coefficient of $x^2$ in the expansion of [[given]].", "The coefficient is [[answer]].",
    {"given": "(1 + a*x)^n", "power": "2", "answer": "n*(n-1)/2*a^2"}, [param("a", 1, 4), param("n", 4, 7)],
    [("Forgets the binomial coefficient.", "a^2"), ("Squares the binomial coefficient.", "n*(n-1)*a^2")])
EVALUATE = make(
    "evaluate", "Find the value of [[given]].", "The value is [[answer]].",
    {"given": "(a^3)^(2/3)", "answer": "a^2"}, [param("a", 2, 12)],
    [("Takes the cube only.", "a^3"), ("Divides the powers.", "a^(3/2)"), ("Divides by three.", "a^2/3")])
EQUIVALENT = make(
    "equivalent", "Which of these are equal to [[given]]? Select all that apply.", "Expanding the brackets shows which.",
    {"given": "(x + a)^2 - b^2"}, [param("a", 1, 5), param("b", 1, 5)],
    [("Leaves out the middle term.", "x^2 + a^2 - b^2"), ("Squares the whole difference.", "(x + a - b)^2")],
    ["a != b"], ["(x + a - b)*(x + a + b)", "x^2 + 2*a*x + a^2 - b^2", "x*(x + 2*a) + a^2 - b^2"])

ALL = [EXPAND, FACTORISE, SIMPLIFY, DERIVATIVE, DERIVATIVE_AT, INTEGRAL, DEFINITE, ROOTS, COEFFICIENT, EVALUATE, EQUIVALENT]


def maths_spans(text):
    return re.findall(r"\$([^$]+)\$", text)


class EveryRelationTests(SimpleTestCase):
    def test_each_makes_many_versions_that_pass_the_structure_checks(self):
        for data in ALL:
            with self.subTest(data["relation"]):
                versions = template.versions_of(data)
                self.assertGreaterEqual(len(versions), 10)
                for v in versions:
                    right = [o for o in v["options"] if o["correct"]]
                    if v["kind"] == "mcq":
                        self.assertEqual((len(v["options"]), len(right)), (4, 1))
                    else:
                        self.assertEqual(len(v["options"]), 5)
                        self.assertIn(len(right), (2, 3))
                    texts = [o["text"] for o in v["options"]]
                    self.assertEqual(len(set(texts)), len(texts), texts)

    def test_everything_shown_renders(self):
        for data in ALL:
            for v in template.versions_of(data)[:25]:
                for text in (v["question"], v["solution"], *(o["text"] for o in v["options"]), *(o.get("why", "") for o in v["options"])):
                    for span in maths_spans(text):
                        with self.subTest(data["relation"], span=span):
                            ET.fromstring(to_mathml(span))

    def test_no_placeholder_is_left_in_the_text(self):
        for data in ALL:
            for v in template.versions_of(data)[:25]:
                for text in (v["question"], v["solution"]):
                    self.assertNotIn("[[", text)

    def test_the_same_template_gives_the_same_versions(self):
        for data in (EXPAND, ROOTS):
            first = [v["question"] for v in template.versions_of(data)]
            self.assertEqual(first, [v["question"] for v in template.versions_of(copy.deepcopy(data))])

    def test_a_drawn_version_is_a_plain_question(self):
        drawn = template.draw(EXPAND, 8, seed=2)
        self.assertEqual(len(drawn), 8)
        self.assertEqual(len({v["question"] for v in drawn}), 8)
        self.assertEqual(template.options_for(EXPAND, drawn[0]), drawn[0]["options"])


class KeysAreWorkedOutTests(SimpleTestCase):
    def key(self, data, **env):
        for v in template.versions_of(data):
            if all(str(v["env"][k]) == str(val) for k, val in env.items()) or \
                    (data is FACTORISE and sorted(map(str, v["env"].values())) == sorted(map(str, env.values()))):
                return next(o["text"] for o in v["options"] if o["correct"]), v
        self.fail("no such version")

    def test_expand(self):
        text, _ = self.key(EXPAND, a=3, b=2)
        self.assertEqual(text, "$9x^{2} + 12x + 4$")
        self.assertEqual(self.key(EXPAND, a=1, b=1)[0], "$x^{2} + 2x + 1$")

    def test_factorise(self):
        self.assertEqual(self.key(FACTORISE, a=2, b=5)[0], r"$\left(x + 2\right)\left(x + 5\right)$")

    def test_simplify(self):
        self.assertEqual(self.key(SIMPLIFY, a=2, b=3)[0], r"$\frac{x - 2}{x + 3}$")

    def test_derivative(self):
        self.assertEqual(self.key(DERIVATIVE, a=2, b=3)[0], r"$6x^{2} + 3\cos\left(x\right)$")

    def test_derivative_at(self):
        # y = 2x² + 3x, gradient 4x + 3, at x = 2.
        self.assertEqual(self.key(DERIVATIVE_AT, a=2, b=3, c=2)[0], "$11$")

    def test_integral_has_a_constant_and_one_wrong_option_without_it(self):
        text, version = self.key(INTEGRAL, a=3, b=4)
        self.assertEqual(text, "$x^{3} + 4x + c$")
        reasons = [o.get("why") for o in version["options"] if not o["correct"]]
        self.assertIn("A constant of integration, $+c$, is needed.", reasons)
        self.assertIn("$x^{3} + 4x$", [o["text"] for o in version["options"]])

    def test_definite_integral(self):
        # ∫ from 0 to 3 of 3x² dx = 27.
        self.assertEqual(self.key(DEFINITE, a=3, b=3)[0], "$27$")
        self.assertEqual(self.key(DEFINITE, a=1, b=2)[0], r"$\frac{8}{3}$")

    def test_roots_in_increasing_order(self):
        self.assertEqual(self.key(ROOTS, a=5, b=2)[0], r"$x = 2 \text{ or } x = 5$")

    def test_a_coefficient(self):
        # (1 + 2x)^5: the x² term is C(5,2) × 4 = 40.
        self.assertEqual(self.key(COEFFICIENT, a=2, n=5)[0], "$40$")

    def test_a_fractional_power_is_exact(self):
        self.assertEqual(self.key(EVALUATE, a=3)[0], "$9$")

    def test_a_question_reads_in_full(self):
        _, version = self.key(EXPAND, a=3, b=2)
        self.assertEqual(version["question"], r"Expand and simplify $\left(3x + 2\right)^{2}$.")
        self.assertEqual(version["solution"], "Expanding the bracket gives $9x^{2} + 12x + 4$.")
        _, version = self.key(DERIVATIVE_AT, a=2, b=3, c=2)
        self.assertEqual(version["question"], r"Find the gradient of $y = 2x^{2} + 3x$ at $x = 2$.")

    def test_a_negative_number_is_written_with_its_sign(self):
        data = copy.deepcopy(EXPAND)
        data["parameters"] = [param("a", 1, 3), param("b", -4, -1)]
        data["slots"][0]["expression"] = "(a*x + b)^2"
        found = [v["question"] for v in template.versions_of(data)]
        self.assertIn(r"Expand and simplify $\left(2x - 3\right)^{2}$.", found)


class OptionsTests(SimpleTestCase):
    def test_no_wrong_option_is_equal_to_the_key_and_none_equal_each_other(self):
        for data in (EXPAND, DERIVATIVE, SIMPLIFY, INTEGRAL):
            for v in template.versions_of(data)[:30]:
                texts = [o["text"].strip("$") for o in v["options"]]
                self.assertEqual(len(set(texts)), len(texts))

    def test_options_are_checked_against_the_given_expression(self):
        # A mistake that is really right is never offered as wrong.
        data = copy.deepcopy(EXPAND)
        data["mistakes"] = [{"why": "Not a mistake at all.", "expression": "a^2*x^2 + 2*a*b*x + b^2"},
                            {"why": "Also fine.", "expression": "(a*x + b)*(a*x + b)"}]
        for v in template.versions_of(data):
            keys = [o for o in v["options"] if o["correct"]]
            self.assertEqual(len(keys), 1)
            self.assertFalse([o for o in v["options"] if o.get("why") in ("Not a mistake at all.", "Also fine.")])

    def test_code_fills_the_gaps_when_the_model_gives_few_mistakes(self):
        data = copy.deepcopy(EXPAND)
        data["mistakes"] = data["mistakes"][:2]
        v = template.versions_of(data)[0]
        self.assertEqual(len(v["options"]), 4)
        self.assertEqual(sum(1 for o in v["options"] if o.get("why")), 2)

    def test_the_model_s_wording_of_a_mistake_is_kept_with_its_option(self):
        v = template.versions_of(EXPAND)[0]
        reasons = {o["text"]: o["why"] for o in v["options"] if o.get("why")}
        self.assertTrue(set(reasons.values()) <= {m["why"] for m in EXPAND["mistakes"]})

    def test_polynomial_options_are_all_in_descending_powers(self):
        for v in template.versions_of(EXPAND)[:20]:
            for o in v["options"]:
                terms = re.findall(r"x\^\{(\d)\}", o["text"])
                self.assertEqual(terms, sorted(terms, reverse=True))

    def test_every_option_of_a_factorised_answer_is_factorised(self):
        for v in template.versions_of(FACTORISE)[:25]:
            for o in v["options"]:
                self.assertIn(r"\left(", o["text"])

    def test_roots_are_all_written_the_same_way(self):
        for v in template.versions_of(ROOTS)[:25]:
            for o in v["options"]:
                self.assertRegex(o["text"], r"^\$x = ")

    def test_equivalent_forms_are_shown_as_written_and_none_is_the_question(self):
        for v in template.versions_of(EQUIVALENT)[:25]:
            self.assertEqual(v["kind"], "maq")
            given = re.search(r"equal to \$(.*?)\$", v["question"])[1]
            for o in v["options"]:
                self.assertNotEqual(o["text"].strip("$"), given)
            right = [parse_option(o["text"]) for o in v["options"] if o["correct"]]
            wrong = [parse_option(o["text"]) for o in v["options"] if not o["correct"]]
            self.assertTrue(all(equivalent(r, right[0]) for r in right))
            self.assertFalse(any(equivalent(w, right[0]) for w in wrong))


def parse_option(text):
    """Read an option back (it is LaTeX of our own printing), by turning the few commands used into typed form."""
    latex = text.strip("$")
    latex = re.sub(r"\\left|\\right", "", latex)
    latex = latex.replace(r"\times", "*").replace("{", "(").replace("}", ")")
    latex = re.sub(r"\^\((\d+)\)", r"^\1", latex)
    return parse(latex).tree


class RejectionTests(SimpleTestCase):
    def rejected(self, data, fragment):
        with self.assertRaises(Bad) as caught:
            template.versions_of(data)
        self.assertIn(fragment, str(caught.exception))

    def changed(self, base, **edits):
        data = copy.deepcopy(base)
        for key, value in edits.items():
            data[key] = value
        return data

    def with_slot(self, base, name, expression):
        data = copy.deepcopy(base)
        for slot in data["slots"]:
            if slot["name"] == name:
                slot["expression"] = expression
        return data

    def test_an_answer_that_is_wrong_is_rejected(self):
        self.rejected(self.with_slot(EXPAND, "answer", "a^2*x^2 + a*b*x + b^2"), "disagrees")
        self.rejected(self.with_slot(DERIVATIVE, "answer", "3*a*x^2 - b*cos(x)"), "disagrees")
        self.rejected(self.with_slot(ROOTS, "answer", "a, -b"), "disagree")
        self.rejected(self.with_slot(COEFFICIENT, "answer", "n*a^2"), "disagrees")
        self.rejected(self.with_slot(DERIVATIVE_AT, "answer", "2*a*c"), "disagrees")
        self.rejected(self.with_slot(DEFINITE, "answer", "a*b^3"), "disagrees")
        self.rejected(self.with_slot(EVALUATE, "answer", "a^3"), "disagrees")
        self.rejected(self.with_slot(SIMPLIFY, "answer", "(x+a)/(x+b)"), "disagrees")

    def test_a_wrong_antiderivative_is_rejected(self):
        self.rejected(self.with_slot(INTEGRAL, "answer", "a*x^3 + b*x"), "differentiate back")

    def test_text_that_cannot_be_read_or_uses_unknown_letters(self):
        self.rejected(self.with_slot(EXPAND, "given", "(a*x + b"), "cannot be read")
        self.rejected(self.with_slot(EXPAND, "given", "(a*x + z)^2"), "letter")
        self.rejected(self.with_slot(EXPAND, "given", "__import__('os')"), "cannot be read")
        self.rejected(self.changed(EXPAND, mistakes=[{"why": "x", "expression": "a*x + k"}, {"why": "y", "expression": "a"}]), "letter")

    def test_slots_and_parameters(self):
        self.rejected(self.changed(EXPAND, stem="Expand something."), "does not show")
        self.rejected(self.changed(EXPAND, stem="Expand [[given]] and [[nothing]]."), "not given")
        self.rejected(self.changed(EXPAND, stem="Expand [[given]]. The answer is [[answer]]."), "gives away")
        self.rejected(self.changed(EXPAND, parameters=[param("a", 1, 6), param("a", 1, 6)]), "different")
        self.rejected(self.changed(EXPAND, parameters=[param("x", 1, 6), param("b", 1, 6)]), "different")
        self.rejected(self.changed(EXPAND, parameters=[param("a", 6, 1), param("b", 1, 6)]), "impossible")
        self.rejected(self.changed(EXPAND, parameters=[param("a", 1, 99), param("b", 1, 6)]), "too wide")
        self.rejected(self.changed(EXPAND, parameters=[param(n, 1, 3) for n in "abcdf"]), "many")
        self.rejected(self.changed(EXPAND, relation="nonsense"), "unknown")
        data = copy.deepcopy(EXPAND)
        data["slots"] = [s for s in data["slots"] if s["name"] != "answer"]
        self.rejected(data, "missing")

    def test_wording_rules(self):
        self.rejected(self.changed(EXPAND, stem="Expand [[given]] to get x² + 1."), "LaTeX")
        self.rejected(self.changed(EXPAND, stem="Expand [[given]] for x^2."), "plain text")
        self.rejected(self.changed(EXPAND, stem="Expand [[given]]. Refer to the figure above, shown below."), "cannot see")
        self.rejected(self.changed(EXPAND, stem="Find and calculate and work out [[given]]."), "more than one")
        self.rejected(self.changed(EXPAND, stem="Expand $[[a]]x + [[given]]$."), "inside maths")

    def test_prose_must_not_hold_bare_symbols_or_plain_maths(self):
        self.rejected(self.changed(EXPAND, stem="Expand [[given]], where x is the variable."), "LaTeX")
        self.rejected(self.changed(EXPAND, stem="Expand [[given]]. Use x^2 for the square."), "plain")
        self.rejected(self.changed(EXPAND, mistakes=[{"why": "Forgot the b term.", "expression": "a"},
                                                       {"why": "Fine.", "expression": "b"}]), "LaTeX")
        self.rejected(self.changed(EXPAND, solution="Multiply out to get [[answer]] when [[z]] is 3."), "not a parameter")
        # An article is not a symbol, and neither is a symbol in LaTeX.
        ok = self.changed(EXPAND, stem="Expand and simplify [[given]], a product with $x$ in it.")
        self.assertGreaterEqual(len(template.versions_of(ok)), 10)

    def test_a_parameter_letter_is_not_a_symbol_in_the_text(self):
        self.rejected(self.changed(EXPAND, solution="The middle term is $2abx$, so it gives [[answer]]."), "parameter")
        ok = self.changed(EXPAND, solution="The middle term is $2pqx$, so it gives [[answer]]. A unit such as $\\mathrm{a}$ is fine.")
        self.assertGreaterEqual(len(template.versions_of(ok)), 10)

    def test_roots_need_an_equation(self):
        self.rejected(self.with_slot(ROOTS, "given", "x^2 - (a+b)*x + a*b"), "with =")

    def test_a_curve_in_an_area_question_is_not_bracketed(self):
        data = self.changed(DEFINITE, stem="Find the area under the curve $y = [[given]]$ from $x = [[lower]]$ to $x = [[upper]]$.")
        for v in template.versions_of(data)[:10]:
            self.assertNotIn(r"\left(", v["question"])

    def test_an_integrand_is_not_bracketed_twice(self):
        data = self.changed(INTEGRAL, stem="Find $\\int\\left([[given]]\\right)\\,\\mathrm{d}x$.")
        for v in template.versions_of(data)[:10]:
            self.assertNotIn(r"\left(\left(", v["question"])
        for v in template.versions_of(INTEGRAL)[:10]:
            self.assertIn(r"\left(", v["question"])

    def test_too_few_versions_or_mistakes(self):
        self.rejected(self.changed(EXPAND, parameters=[param("a", 1, 2), param("b", 1, 2)]), "fewer than ten")
        self.rejected(self.changed(EXPAND, mistakes=EXPAND["mistakes"][:1]), "fewer than two")
        self.rejected(self.changed(FACTORISE, slots=[{"name": "given", "expression": "(x+a)*(x+b)"},
                                                      {"name": "answer", "expression": "(x+a)*(x+b)"}]), "fewer than ten")

    def test_constraints_that_cannot_be_read(self):
        self.rejected(self.changed(EXPAND, constraints=["a > b > 1"]), "single comparison")
        self.rejected(self.changed(EXPAND, constraints=["a > z"]), "letter")

    def test_what_is_not_the_right_kind_of_thing(self):
        self.rejected(self.with_slot(EXPAND, "given", "sin(x)*(a*x+b)"), "not a polynomial")
        self.rejected(self.with_slot(SIMPLIFY, "given", "sin(x)/(x+a)"), "ratio")
        self.rejected(self.with_slot(DERIVATIVE_AT, "at", "x"), "point")
        self.rejected(self.with_slot(COEFFICIENT, "power", "x"), "power")
        self.rejected(self.with_slot(EVALUATE, "given", "a*x"), "only numbers")
        self.rejected(self.changed(EQUIVALENT, equivalents=["x^2 + a^2"] * 3), "not")
        self.rejected(self.changed(EQUIVALENT, equivalents=["(x+a)^2 - b^2"]), "fewer than three")
        self.rejected(self.changed(EXPAND, equivalents=["a"]), "does not use")

    def test_a_definite_integral_of_more_than_a_polynomial_needs_an_antiderivative(self):
        data = self.with_slot(DEFINITE, "given", "a*sin(x)")
        self.rejected(data, "needs an antiderivative")


class OwnAnswerTests(SimpleTestCase):
    """A given made only of parameters prints as its value, so the question would show its own answer."""

    def refused(self, given, answer):
        data = make("evaluate", "Evaluate [[given]] exactly.", "It is [[answer]].", {"given": given, "answer": answer},
                    [param("p", 2, 12), param("q", 20, 70), param("r", 2, 9)], [("Wrong order.", "p*q + r")])
        with self.assertRaises(Bad):
            template.versions_of(data)

    def test_a_sum_of_parameters_is_refused(self):
        self.refused("q + p*r", "q + p*r")

    def test_a_ratio_of_parameters_is_refused(self):
        self.refused("(p^2 - q^2)/(p - q)", "p + q")

    def test_a_given_with_its_own_numbers_in_it_is_still_a_question(self):
        data = make("evaluate", "Find the value of [[given]].", "The value is [[answer]].",
                    {"given": "(8^(1/3)) * a", "answer": "2*a"}, [param("a", 2, 12)],
                    [("Takes the cube.", "8*a"), ("Halves.", "a/2"), ("Adds.", "8 + a")])
        self.assertGreaterEqual(len(template.versions_of(data)), 10)


class TidyParametersTests(SimpleTestCase):
    def test_parameters_take_free_letters_everywhere_they_appear(self):
        data = make(
            "derivative", "Differentiate $y = [[given]]$ when the number is [[k]].",
            "The derivative of $e^{kx}$ is $ke^{kx}$, here [[answer]].",
            {"given": "exp(k*x) + n*x", "answer": "k*exp(k*x) + n"}, [param("k", 2, 6), param("n", 1, 9)],
            [("Forgets the chain rule.", "exp(k*x) + n"), ("Keeps the power.", "k*exp(k*x) + n*x")], ["k != n"])
        tidy = template.tidy_parameters(data)
        self.assertEqual([p["name"] for p in tidy["parameters"]], ["p", "q"])
        self.assertEqual(tidy["slots"][0]["expression"], "exp(p*x) + q*x")
        self.assertEqual(tidy["constraints"], ["p != q"])
        self.assertEqual(tidy["mistakes"][1]["expression"], "p*exp(p*x) + q*x")
        self.assertIn("[[p]]", tidy["stem"])
        # The general rule in the solution still uses its own letters.
        self.assertIn("ke^{kx}", tidy["solution"])
        self.assertGreaterEqual(len(template.versions_of(tidy)), 10)

    def test_functions_and_the_variable_are_never_renamed(self):
        data = make("derivative", "Differentiate $y = [[given]]$.", "Gives [[answer]].",
                    {"given": "k*sin(x) + e^x", "answer": "k*cos(x) + e^x"}, [param("k", 2, 20)],
                    [("Wrong sign.", "-k*cos(x) + e^x"), ("Keeps sine.", "k*sin(x) + e^x")])
        tidy = template.tidy_parameters(data)
        self.assertEqual(tidy["slots"][0]["expression"], "p*sin(x) + e^x")

    def test_nothing_changes_when_every_name_is_already_fine(self):
        data = copy.deepcopy(EXPAND)
        data["parameters"] = [param("p", 1, 6), param("q", 1, 6)]
        self.assertIs(template.tidy_parameters(data), data)
