"""MathML without LaTeX, as OpenStax writes it, becomes LaTeX STYK can display."""

from django.test import SimpleTestCase

from courses.maths import to_mathml
from drafting.extraction import web


def page(*equations):
    body = " and ".join(equations)
    return f"<html><body><main><p>{'Words ' * 210}</p><p>So {body} holds.</p></main></body></html>".encode()


def maths(inner, display=False):
    mode = ' display="block"' if display else ""
    # OpenStax wraps each equation in semantics, with a content MathML copy that must be ignored.
    return (f'<math{mode}><semantics><mrow>{inner}</mrow>'
            f'<annotation-xml encoding="MathML-Content"><ci>ignored</ci></annotation-xml></semantics></math>')


class MathMLTests(SimpleTestCase):
    def read(self, *equations):
        text, warnings = web.read(page(*equations))
        return text.split("So ", 1)[1], warnings

    def test_scripts_fractions_and_greek_in_any_token(self):
        text, warnings = self.read(maths(
            "<mn>Δ</mn><mi>x</mi><mo>=</mo><msub><mi>v</mi><mrow><mn>0</mn></mrow></msub><mi>t</mi>"
            "<mo>+</mo><mfrac><mn>1</mn><mn>2</mn></mfrac><mi>a</mi><msup><mi>t</mi><mn>2</mn></msup>"))
        self.assertIn(r"$\Delta x=v_{0}t+\frac{1}{2}at^{2}$", text)
        self.assertEqual(warnings, ["Pictures on the web page were not read."])
        self.assertNotIn("ignored", text)

    def test_a_bar_over_a_symbol_is_an_average_and_display_maths_stays_display(self):
        text, _ = self.read(maths("<mover><mi>v</mi><mo>-</mo></mover><mo>=</mo><mfrac><mrow><msub><mi>v</mi>"
                                  "<mn>0</mn></msub><mo>+</mo><mi>v</mi></mrow><mn>2</mn></mfrac>", display=True))
        self.assertIn(r"$$\bar{v}=\frac{v_{0}+v}{2}$$", text)

    def test_functions_degrees_roots_and_words(self):
        text, _ = self.read(maths(
            "<mtext>sin</mtext><mi>θ</mi><mo>=</mo><msqrt><mn>3</mn></msqrt><mo>/</mo><mn>2</mn>"
            "<mtext>at</mtext><mn>60º</mn>"))
        self.assertIn(r"\sin \theta =\sqrt{3}/2\text{at}60^{\circ}", text)

    def test_aligned_rows_become_equations_of_their_own(self):
        text, warnings = self.read(maths(
            "<mtable><mtr><mtd><mi>a</mi><mo>=</mo><mn>1</mn></mtd></mtr>"
            "<mtr><mtd><mi>b</mi><mo>=</mo><mn>2</mn></mtd></mtr></mtable>"))
        self.assertIn("$$a=1$$ $$b=2$$", text)
        self.assertEqual(len(warnings), 1)

    def test_a_tex_annotation_wins_over_the_markup(self):
        text, _ = self.read('<math><semantics><mi>z</mi><annotation encoding="application/x-tex">E=mc^2'
                            '</annotation></semantics></math>')
        self.assertIn("$E=mc^2$", text)

    def test_what_cannot_be_converted_keeps_its_characters_and_is_counted(self):
        text, warnings = self.read(maths("<mmultiscripts><mi>C</mi><mn>14</mn><none/></mmultiscripts>"),
                                   maths("<mi>y</mi>"))
        self.assertIn("C14 and", text)
        self.assertIn("$y$", text)
        self.assertEqual(warnings[1], "1 equation(s) on the page could not be converted. Check the notes where they "
                                      "should be.")

    def test_text_inside_maths_cannot_break_out(self):
        text, _ = self.read(maths("<mtext>$x$ {and} 50%</mtext>"))
        self.assertIn(r"$\text{\$x\$ \{and\} 50\%}$", text)
        for equation in text.split("$")[1::2]:
            self.assertNotIn("<", equation)

    def test_every_equation_produced_renders(self):
        text, _ = self.read(maths("<msubsup><mi>x</mi><mn>1</mn><mn>2</mn></msubsup>"),
                            maths("<mroot><mi>x</mi><mn>3</mn></mroot>"),
                            maths("<mfenced><mi>a</mi><mi>b</mi></mfenced>"),
                            maths("<mover><mi>F</mi><mo>→</mo></mover>"))
        found = [part for part in text.split("$") if part.strip() and part.strip() not in ("and", "holds.")]
        self.assertEqual(len(found), 4)
        for latex in found:
            to_mathml(latex, False)


def table(*rows):
    return "<mtable>" + "".join("<mtr>" + "".join(f"<mtd>{cell}</mtd>" for cell in row) + "</mtr>" for row in rows) + "</mtable>"


class TableTests(SimpleTestCase):
    """Binomial coefficients, vectors, piecewise definitions and stacks of working, as pages write them."""

    def read(self, *equations):
        text, warnings = web.read(page(*equations))
        return text.split("So ", 1)[1], warnings

    def test_a_binomial_written_as_a_table_between_brackets(self):
        # OpenStax: the bracket, a wrapper holding only the table, and the bracket.
        text, warnings = self.read(maths(
            "<mo>(</mo><mrow>" + table(["<mi>n</mi>"], ["<mn>2</mn>"]) + "</mrow><mo>)</mo><msup><mi>x</mi><mn>2</mn></msup>"))
        self.assertIn(r"$\begin{pmatrix} n \\ 2 \end{pmatrix}x^{2}$", text)
        self.assertEqual(warnings, ["Pictures on the web page were not read."])

    def test_a_binomial_written_as_a_fraction_without_a_bar(self):
        text, _ = self.read(maths('<mo>(</mo><mfrac linethickness="0"><mi>n</mi><mi>r</mi></mfrac><mo>)</mo>'))
        self.assertIn(r"(\binom{n}{r})", text)
        text, _ = self.read(maths('<mfrac linethickness="1"><mi>n</mi><mi>r</mi></mfrac>'))
        self.assertIn(r"\frac{n}{r}", text)

    def test_a_column_vector_and_a_matrix(self):
        text, _ = self.read(maths("<mi>v</mi><mo>=</mo><mfenced>" + table(["<mn>3</mn>"], ["<mn>-2</mn>"]) + "</mfenced>"),
                            maths("<mo>[</mo>" + table(["<mn>1</mn>", "<mn>2</mn>"], ["<mn>3</mn>", "<mn>4</mn>"]) + "<mo>]</mo>"))
        self.assertIn(r"\begin{pmatrix} 3 \\ -2 \end{pmatrix}", text)
        self.assertIn(r"\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}", text)

    def test_a_piecewise_definition(self):
        text, warnings = self.read(maths(
            "<mi>f</mi><mo>=</mo><mo>{</mo>" + table(["<mn>1</mn>", "<mtext>if x>0</mtext>"], ["<mn>0</mn>", "<mtext>otherwise</mtext>"])))
        self.assertIn(r"\begin{cases} 1 & \text{if x>0} \\ 0 & \text{otherwise} \end{cases}", text)
        self.assertEqual(len(warnings), 1)

    def test_a_table_inside_a_table_of_equations_is_flattened_and_blank_rows_are_dropped(self):
        inner = table(["<mi>a</mi><mo>=</mo><mn>1</mn>"], ["<mi>b</mi><mo>=</mo><mn>2</mn>"])
        text, warnings = self.read(maths(table([inner], [""], ["<mi>c</mi><mo>=</mo><mn>3</mn>"])))
        self.assertIn("$$a=1$$ $$b=2$$ $$c=3$$", text)
        self.assertEqual(len(warnings), 1)

    def test_a_bare_table_in_the_middle_of_a_line_is_still_refused_and_counted(self):
        text, warnings = self.read(maths("<mi>x</mi><mo>=</mo>" + table(["<mn>1</mn>"], ["<mn>2</mn>"]) + "<mi>y</mi>"))
        self.assertNotIn("begin", text)
        self.assertEqual(len(warnings), 2)

    def test_an_empty_table_is_refused(self):
        _, warnings = self.read(maths("<mo>(</mo>" + table([""], [""]) + "<mo>)</mo>"))
        self.assertEqual(len(warnings), 2)

    def test_everything_produced_renders(self):
        text, _ = self.read(
            maths("<mo>(</mo>" + table(["<mi>n</mi>"], ["<mi>k</mi>"]) + "<mo>)</mo>"),
            maths("<mo>{</mo>" + table(["<mn>1</mn>", "<mtext>x</mtext>"], ["<mn>2</mn>", "<mtext>y</mtext>"])),
            maths('<mo>(</mo><mfrac linethickness="0"><mn>5</mn><mn>2</mn></mfrac><mo>)</mo>'))
        found = [part for part in text.split("$") if part.strip() and part.strip() not in ("and", "holds.")]
        self.assertEqual(len(found), 3)
        for latex in found:
            to_mathml(latex, False)
