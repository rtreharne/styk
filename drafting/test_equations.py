import io
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from docx import Document
from docx.oxml import parse_xml
from lxml import etree
from pptx import Presentation

from courses.templatetags.richtext import maths_problem
from drafting import jobs
from drafting.draft import CodeExample, Draft, DraftObjective, draft_block
from drafting.extraction import Extracted, extract
from drafting.models import DraftJob
from drafting.science import looks_mathematical
from drafting.tests import GOOD, DraftingTestCase
from drafting.verbatim import Source
from llm import client
from llm.style import MATHS
from practice import checks

M = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
FILLER = "These background words are here so that enough text is found. " * 8


def r(text, style=""):
    properties = f'<m:rPr><m:sty m:val="{style}"/></m:rPr>' if style else ""
    return f"<m:r>{properties}<m:t>{text}</m:t></m:r>"


WAVE = r("λ") + r("=", "p") + f"<m:f><m:num>{r('v')}</m:num><m:den>{r('f')}</m:den></m:f>"
EVERYTHING = (
    f"<m:sSub><m:e>{r('y')}</m:e><m:sub>{r('1')}</m:sub></m:sSub>"
    f"<m:sSup><m:e>{r('A')}</m:e><m:sup>{r('2')}</m:sup></m:sSup>"
    f"<m:rad><m:deg/><m:e>{r('x')}</m:e></m:rad>"
    f"<m:d><m:e>{r('n')}</m:e></m:d>"
    f"<m:func><m:fName>{r('sin', 'p')}</m:fName><m:e>{r('θ')}</m:e></m:func>"
    f"<m:acc><m:accPr><m:chr m:val=\"⃗\"/></m:accPr><m:e>{r('F')}</m:e></m:acc>"
    f"<m:nary><m:naryPr><m:chr m:val=\"∑\"/></m:naryPr><m:sub>{r('i')}</m:sub><m:sup/><m:e>{r('𝑥')}</m:e></m:nary>"
    + r("m s", "p") + r("50%")
)


def word_file(*equations):
    document = Document()
    document.add_paragraph(FILLER)
    for inside in equations:
        paragraph = document.add_paragraph("Here ")
        paragraph._p.append(parse_xml(f"<m:oMath {M}>{inside}</m:oMath>"))
        paragraph.add_run(" there.")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class EquationTests(SimpleTestCase):
    def test_word_equations_become_latex_that_can_be_shown(self):
        found = extract(word_file(WAVE, EVERYTHING), "docx")
        self.assertIn(r"Here $\lambda =\frac{v}{f}$ there.", found.text)
        for part in (r"y_{1}", r"A^{2}", r"\sqrt{x}", r"\left( n \right)", r"\sin \theta", r"\vec{F}",
                     r"\sum_{i} x", r"\mathrm{m\,s}", r"50\%"):
            self.assertIn(part, found.text)
        self.assertIsNone(maths_problem(found.text))
        self.assertEqual(found.warnings, [])

    def test_what_cannot_be_converted_keeps_its_letters_and_is_reported(self):
        found = extract(word_file(f"<m:m><m:mr><m:e>{r('abc')}</m:e></m:mr></m:m>"), "docx")
        self.assertIn("Here abc there.", found.text)
        self.assertIn("could not be converted", found.warnings[0])

    def test_powerpoint_equations_are_read_from_inside_their_wrapper(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = FILLER
        body = slide.placeholders[1]
        body.text = "Speed "
        namespaces = (f'{M} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                      'xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main"')
        body.text_frame.paragraphs[0]._p.append(
            etree.fromstring(f"<a14:m {namespaces}><m:oMath>{WAVE}</m:oMath></a14:m>"))
        shape = body._element
        wrapper = etree.SubElement(shape.getparent(),
                                   "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent")
        choice = etree.SubElement(wrapper, "{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice")
        choice.set("Requires", "a14")
        choice.append(shape)
        buffer = io.BytesIO()
        deck.save(buffer)
        self.assertIn(r"Speed $\lambda =\frac{v}{f}$", extract(buffer.getvalue(), "pptx").text)


class MathsAwarenessTests(SimpleTestCase):
    reply = Draft(title="Gene control", objectives=[DraftObjective(objective="Use $v = f\\lambda$", notes=["Speed is a product."],
                                             code_examples=[])])

    def draft(self, text, **more):
        with mock.patch.object(client, "ask", return_value=self.reply) as ask:
            draft_block(text, payer=None, **more)
        return ask.call_args.kwargs

    def test_the_model_is_asked_for_latex_only_where_there_is_maths(self):
        self.assertNotIn(MATHS, self.draft("Genes are read to make proteins.")["system"])
        self.assertIn(MATHS, self.draft("The speed is $v$.")["system"])
        sent = self.draft("Words.", pdf=b"%PDF", pdf_pages=3)
        self.assertEqual((sent["pdf"], sent["pdf_pages"]), (b"%PDF", 3))
        self.assertNotIn("Words.", sent["user"])
        self.assertTrue(looks_mathematical("λ θ Δ"))
        self.assertFalse(looks_mathematical("It costs $5 and $10."))

    def test_a_shared_equation_is_not_copying_but_a_shared_sentence_is(self):
        equation = r"$x = \dfrac{\lambda D}{a} = \dfrac{5 \times 10^{-7} \times 2.0}{1.0 \times 10^{-3}}$"
        sentence = "the fringe spacing grows steadily as the screen is moved much further away from both slits"
        source = Source(f"{equation} and {sentence}.")
        self.assertFalse(source.is_copied_by(f"Spacing: {equation}"))
        self.assertTrue(source.is_copied_by(sentence))

    def test_unset_maths_is_rejected_only_where_the_notes_have_maths(self):
        options = [{"text": t, "correct": i == 0} for i, t in enumerate(["λ/2", "λ", "2λ", "4λ"])]
        self.assertIsNone(checks.generated_problem("mcq", "Which?", options, []))
        self.assertIn("LaTeX", checks.generated_problem("mcq", "Which?", options, [], maths=True))

    def test_long_latex_does_not_make_an_option_look_long(self):
        texts = [r"$\dfrac{\lambda}{\mathrm{m\,s^{-1}}}\times\theta$", "$2$", "$3$", "$4$"]
        options = [{"text": t, "correct": i == 0} for i, t in enumerate(texts)]
        self.assertIsNone(checks.generated_problem("mcq", "Which?", options, []))


class WholePdfTests(DraftingTestCase):
    def draft_pdf(self, pages, tick):
        data = {"material": SimpleUploadedFile("notes.pdf", b"%PDF-1.4 secret"), "rights": "on"}
        if tick:
            data["whole_pdf"] = "on"
        self.client.post(self.url("block_upload"), data)
        with mock.patch.object(jobs, "extract", return_value=Extracted("Words about λ θ Δ. " * 20)), \
                mock.patch.object(jobs.pdf, "page_count", return_value=pages), \
                mock.patch.object(client, "ask", return_value=GOOD) as ask:
            jobs.run(DraftJob.objects.first().pk)
        self.assertEqual(self.left_over(), [])
        return DraftJob.objects.first(), ask

    def test_the_file_is_sent_only_when_asked_for(self):
        job, ask = self.draft_pdf(3, tick=True)
        self.assertEqual(ask.call_args.kwargs["pdf"], b"%PDF-1.4 secret")
        self.assertEqual(job.status, "done")

    def test_otherwise_only_text_goes_and_garbled_maths_is_warned_of(self):
        job, ask = self.draft_pdf(3, tick=False)
        self.assertIsNone(ask.call_args.kwargs["pdf"])
        self.assertIn("often garbled", job.message)

    def test_a_long_pdf_is_not_sent(self):
        job, ask = self.draft_pdf(21, tick=True)
        ask.assert_not_called()
        self.assertEqual(job.status, "failed")
        self.assertIn("20 pages", job.message)
