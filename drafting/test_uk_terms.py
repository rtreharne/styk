from unittest import mock

from django.test import SimpleTestCase

from drafting.draft import Draft, DraftObjective, Rewrites, draft_block
from drafting import uk_terms
from drafting.uk_terms import american_wording, beyond_a_level
from llm import client

SOURCE = "Some quite different source wording about shapes and lines that is not used here. " * 5


def objective(text, *notes):
    return DraftObjective(objective=text, notes=list(notes), code_examples=[])


def draft(first, *later, subject=uk_terms.MATHS):
    """The model's first reply, then its answers to the rewrites that follow."""
    with mock.patch.object(client, "ask", side_effect=[first, *later]) as ask:
        result = draft_block(SOURCE, payer=None, subject=subject)
    return result, ask


class WordsTests(SimpleTestCase):
    def test_american_words_are_found_and_british_ones_are_not(self):
        for text in ["Find the slope of the line", "Write each radical as a power", "The exponent is 3",
                     "Use FOIL", "Remove the parentheses", "Factoring a trinomial", "The absolute value of x",
                     "Divide the rational expressions", "Write in lowest terms", "The Pythagorean theorem",
                     "Find the critical numbers", "The absolute maximum", "Solve f prime of x equal to zero"]:
            self.assertTrue(american_wording(text), text)
        for text in ["Find the gradient of the line", "Write each surd as a power", "The index is 3",
                     "Differentiate the exponential function", "Find the stationary points", "Prime numbers", "Expand the brackets", "Use the modulus",
                     "Divide the algebraic fractions", "Pythagoras' theorem", "Factorising a quadratic"]:
            self.assertIsNone(american_wording(text), text)

    def test_what_is_beyond_a_level_is_found(self):
        for text in ["Use synthetic division", "Find the complex roots", "Descartes' rule of signs",
                     "The Fundamental Theorem of Algebra", "The mean value theorem", "Fermat's theorem", "The Extreme Value Theorem", "Take $i^2 = -1$"]:
            self.assertTrue(beyond_a_level(text), text)
        for text in ["Solve the quadratic equation", "A complex fraction has fractions inside it",
                     "Use long division of polynomials", "Find the roots of the equation"]:
            self.assertIsNone(beyond_a_level(text), text)


class DraftingTests(SimpleTestCase):
    def test_american_wording_is_rewritten_once_in_uk_terms(self):
        first = Draft(title="T", objectives=[objective("Find the slope of a tangent", "The slope is the gradient.")])
        again = Rewrites(passages=["Find the gradient of a tangent", "The gradient is the rate of change."])
        result, ask = draft(first, again)
        self.assertEqual(result.objectives, [("Find the gradient of a tangent",
                                              ["The gradient is the rate of change."])])
        self.assertEqual(result.unfit, 0)
        self.assertEqual(ask.call_count, 2)
        self.assertIn("UK A level", ask.call_args.kwargs["system"])

    def test_what_stays_american_is_left_out_and_never_patched(self):
        first = Draft(title="T", objectives=[objective("Solve equations", "Find the slope.", "Use the gradient.")])
        result, _ = draft(first, Rewrites(passages=["Still the slope."]))
        self.assertEqual(result.objectives, [("Solve equations", ["Use the gradient."])])
        self.assertEqual(result.unfit, 1)

    def test_a_failed_rewrite_leaves_the_passages_out(self):
        first = Draft(title="T", objectives=[objective("Solve equations", "Use the gradient."),
                                             objective("Use the absolute value", "Absolute value is distance.")])
        result, _ = draft(first, client.ModelError("down"))
        self.assertEqual([o for o, _ in result.objectives], ["Solve equations"])
        self.assertEqual(result.unfit, 2)

    def test_passages_beyond_the_level_are_dropped_without_a_call(self):
        first = Draft(title="T", objectives=[objective("Solve", "Use the gradient.", "Use synthetic division."),
                                             objective("Find complex roots", "They come in pairs.")])
        result, ask = draft(first)
        self.assertEqual(result.objectives, [("Solve", ["Use the gradient."])])
        self.assertEqual(result.unfit, 2)
        self.assertEqual(ask.call_count, 1)

    def test_other_courses_are_not_checked(self):
        first = Draft(title="T", objectives=[objective("Find the slope", "Use synthetic division.")])
        with mock.patch.object(client, "ask", return_value=first):
            result = draft_block(SOURCE, payer=None)
        self.assertEqual(result.unfit, 0)
        self.assertEqual(len(result.objectives), 1)


class PhysicsWordsTests(SimpleTestCase):
    def test_american_physics_wording_is_found_and_british_is_not(self):
        for text in ["The net force on the box", "Measured in meters", "A distance of 5 kilometers", "The wire is grounded",
                     "The index of refraction of glass", "The specific heat of water", "The normal force on a block",
                     "A speed of 60 mph", "The slope of the graph", "Rise over run", "The temperature in Fahrenheit", "A mass of 3 pounds", "A rise of 10 feet",
                     "Ionization energy", "The energy is quantized", "Atoms become ionized", "Polarization of light"]:
            self.assertTrue(uk_terms.PHYSICS.american_wording(text), text)
        for text in ["The resultant force on the box", "A voltmeter reads the potential difference", "The parameter k",
                     "Measured in metres", "The refractive index of glass", "The specific heat capacity of water",
                     "The normal contact force", "The ground state of the atom", "The diameter of the wire",
                     "A thermometer", "The net charge on the sphere", "The gradient of the graph",
                     "Ionisation energy", "The energy is quantised", "The size of the atom", "A prize", "Analysis of the results"]:
            self.assertIsNone(uk_terms.PHYSICS.american_wording(text), text)

    def test_what_is_beyond_a_level_physics_is_found(self):
        for text in ["The moment of inertia of a disc", "Angular momentum is conserved", "Time dilation in special relativity",
                     "Maxwell's equations", "The entropy of the gas", "A thin lens forms an image", "The electrical impedance of the circuit"]:
            self.assertTrue(uk_terms.PHYSICS.beyond_a_level(text), text)
        for text in ["The moment of a force about a pivot", "A couple has a torque", "Energy transferred by the current",
                     "Radioactive decay is random", "The force on a charge in a magnetic field",
                     "Stationary waves on a string", "The acoustic impedance of tissue"]:
            self.assertIsNone(uk_terms.PHYSICS.beyond_a_level(text), text)

    def test_physics_is_drafted_in_uk_terms_and_level(self):
        first = Draft(title="T", objectives=[objective("State the net force", "The net force is the vector sum.",
                                                       "Angular momentum is conserved.")])
        again = Rewrites(passages=["State the resultant force", "The resultant force is the vector sum."])
        result, ask = draft(first, again, subject=uk_terms.PHYSICS)
        self.assertEqual(result.objectives, [("State the resultant force", ["The resultant force is the vector sum."])])
        self.assertEqual(result.unfit, 1)
        self.assertIn("UK A level Physics", ask.call_args_list[0].kwargs["system"])
        self.assertIn("UK A level Physics", ask.call_args.kwargs["system"])
