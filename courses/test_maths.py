import xml.etree.ElementTree as ET
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from courses.forms import ObjectiveForm
from courses.maths import MathsError, to_mathml
from courses.models import Block, Course, Objective
from courses.templatetags.richtext import has_maths, inline_code, maths_problem, rich
from llm import client
from practice import checks


class MathmlTests(SimpleTestCase):
    def test_supported_latex_gives_well_formed_mathml(self):
        for source in (
            r"E = mc^2", r"\mathrm{m\,s^{-1}}", r"3.5\,\mathrm{\mu m}", r"\left(3\,\mathrm{mm}\right)^2",
            r"\dfrac{\lambda D}{a}", r"\sin^{-1}\left(\frac{\lambda}{d}\right)", r"46.5^{\circ}", r"f_{\text{max}}",
            r"\sqrt[3]{x_1^2 + y}", r"\lfloor x \rfloor \le 2 \times 10^{-3}", r"\vec{F} = m\vec{a}",
            r"\mathrm{lines\,mm^{-1}}", r"\Delta x \approx \frac12 \lambda", r"x^12", r"\sum_{i=1}^{n} i",
            r"\text{50\% of }\mathbf{v}", r"f'(x) \propto \bar{x}", r"{}^{14}_{6}\mathrm{C}", r"\langle E \rangle",
        ):
            with self.subTest(source=source):
                for display in (False, True):
                    ET.fromstring(to_mathml(source, display))

    def test_what_cannot_be_shown_is_rejected(self):
        for source in (
            "", r"\foo{x}", r"\href{javascript:a}{x}", r"\frac{a}", "x^", "{", "x}", r"\left( x", r"x \right)",
            "x^1^2", "a & b", "50%", r"\begin{aligned}a\end{aligned}", "{" * 50 + "x" + "}" * 50,
            r"\sqrt" * 600, "a\times b", "\frac{1}{2}", "a\nb",
        ):
            with self.subTest(source=source), self.assertRaises(MathsError):
                to_mathml(source)

    def test_every_character_is_escaped(self):
        for source in (r"<script>alert(1)</script>", r"\text{<img src=x onerror=a()>}", "a'<b>"):
            html = to_mathml(source)
            self.assertNotIn("<script", html)
            self.assertNotIn("<img", html)
            self.assertNotIn("<b>", html)
            ET.fromstring(html)

    def test_no_inline_styles_which_the_security_policy_blocks(self):
        self.assertNotIn("style=\"", to_mathml(r"\dfrac{a}{b}\,\mathbf{x}", True).replace("displaystyle=\"", ""))


class TextTests(SimpleTestCase):
    def test_maths_between_dollars_is_set(self):
        html = rich("Speed $v = f\\lambda$ here.\n\n$$\nx = \\frac{\\lambda D}{a}\n$$")
        self.assertIn("<p>Speed <math>", html)
        self.assertIn('<math display="block">', html)
        self.assertIn('class="equation" tabindex="0"', html)

    def test_dollars_that_are_not_maths_stay_as_they_are(self):
        for text in ("It costs $5 and $10 today.", "Pay $5.", "A $ sign alone, $ twice."):
            self.assertEqual(rich(text), f"<p>{text}</p>")
        self.assertEqual(rich(r"Only \$x\$ here"), "<p>Only $x$ here</p>")

    def test_code_keeps_its_dollars(self):
        html = rich("Use `df$col$x` here.\n\n```r\ny <- df$a + df$b\n```")
        self.assertNotIn("<math", html)
        self.assertIn("<code>df$col$x</code>", html)
        self.assertIsNone(maths_problem("`$\\foo$`\n\n```\n$\\foo$\n```"))

    def test_bad_maths_is_shown_escaped_and_reported(self):
        self.assertEqual(inline_code(r"$\foo{<b>}$"), r"$\foo{&lt;b&gt;}$")
        self.assertIn("\\foo is not supported", maths_problem(r"fine $x$, not $\foo$"))
        self.assertTrue(has_maths("$x$"))
        self.assertFalse(has_maths("$5 and $10, `$x$`"))

    def test_options_that_differ_only_in_maths_are_different(self):
        options = [{"text": t, "correct": i == 0} for i, t in enumerate(["$x^2$", "$x_2$", "$x2$", "$2x$"])]
        self.assertIsNone(checks.structure_problem("mcq", "Which?", options))

    def test_generated_questions_with_bad_maths_are_rejected(self):
        options = [{"text": t, "correct": i == 0} for i, t in enumerate(["1", "2", r"$\foo$", "4"])]
        self.assertEqual(checks.generated_problem("mcq", "Which?", options, []), "has maths that cannot be shown")
        self.assertEqual(checks.open_problem(r"Why $\foo$?", []), "has maths that cannot be shown")

    def test_a_reply_with_control_characters_is_rejected(self):
        self.assertTrue(client._has_control_characters({"a": [{"b": "\frac{1}{2}"}]}))
        self.assertTrue(client._has_control_characters(["\beta"]))
        self.assertFalse(client._has_control_characters({"a": ["x\n\ty", 1, True, None]}))


class SavingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email="c@example.org", age_confirmed_at=timezone.now())
        self.course = Course.objects.create(creator=self.user, title="Waves")
        self.block = Block.objects.create(course=self.course, title="One", position=1)
        self.client.force_login(self.user)

    def test_a_creator_is_told_what_cannot_be_shown(self):
        form = ObjectiveForm({"text": r"Use $\foo$", "notes": r"$x^$"})
        self.assertFalse(form.is_valid())
        self.assertIn("text", form.errors)
        self.assertIn("notes", form.errors)

    def test_a_block_with_bad_maths_cannot_be_published(self):
        objective = Objective.objects.create(block=self.block, text="Waves", notes=r"$\foo$", position=1)
        url = reverse("block_publish", args=[self.course.pk, self.block.pk])
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Cannot show the maths")
        self.block.refresh_from_db()
        self.assertIsNone(self.block.published_at)
        objective.notes = r"$\lambda$"
        objective.save()
        self.client.post(url)
        self.block.refresh_from_db()
        self.assertIsNotNone(self.block.published_at)
