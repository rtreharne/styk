"""Adding a block from the course page, and drafting from a web address."""

from io import BytesIO
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from docx import Document
from pptx import Presentation

from drafting import fetch
from drafting.extraction import extract, titles
from drafting.models import DraftJob
from drafting.tests import CANARY, GOOD, MATERIAL, DraftingTestCase

PAGE = (
    "<html><head><title>x</title><style>p{}</style></head><body><nav>Menu words</nav><main>"
    + "".join(f"<p>{line}</p>" for line in MATERIAL.split("\n"))
    + '<pre><code class="language-r">for (i in 1:3) {\n  print(i)\n}</code></pre>'
    + '<math><mi>v</mi><annotation encoding="application/x-tex">v = f\\lambda</annotation></math>'
    + "<script>secret()</script></main><footer>Small print</footer></body></html>"
).encode()


class AddingBlocksTests(DraftingTestCase):
    def add(self, **data):
        return self.client.post(reverse("block_new", args=[self.course.pk]), data)

    def newest(self):
        return self.course.blocks.order_by("pk").last()

    def test_a_file_makes_a_block_that_drafting_names(self):
        self.add(material=SimpleUploadedFile("a.txt", MATERIAL.encode()), rights="on")
        self.assertEqual((self.newest().title, self.newest().untitled), ("New block", True))
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "data-drafting>")
        self.run_job(GOOD)
        self.assertEqual((self.newest().title, self.newest().untitled), ("Gene control", False))
        page = self.client.get(reverse("course", args=[self.course.pk]))
        self.assertContains(page, "Review and publish")
        self.assertIsNone(self.newest().published_at)

    def test_a_typed_title_is_kept(self):
        self.add(title="Mine", material=SimpleUploadedFile("a.txt", MATERIAL.encode()), rights="on")
        self.run_job(GOOD)
        self.assertEqual(self.newest().title, "Mine")

    def test_nothing_is_made_without_the_rights_tick_or_with_both_sources(self):
        before = self.course.blocks.count()
        self.assertContains(self.add(url="https://example.org/a"), "confirm your right")
        self.assertContains(self.add(url="https://example.org/a", rights="on",
                                     material=SimpleUploadedFile("a.txt", b"x")), "not both")
        self.assertContains(self.add(url="http://example.org/a", rights="on"), "starts with https://")
        self.assertEqual(self.course.blocks.count(), before)

    def test_a_web_page_is_drafted_and_neither_it_nor_its_address_is_kept(self):
        address = f"https://example.org/{CANARY}-address"
        self.add(url=address, rights="on")
        with mock.patch.object(fetch, "fetch", return_value=(PAGE, "html")) as got:
            job, _ = self.run_job(GOOD)
        got.assert_called_once_with(address)
        self.assertEqual(job.status, DraftJob.Status.DONE)
        self.assertEqual(self.left_over(), [])
        self.assertNotIn(CANARY, self.stored_text())

    def test_a_page_that_cannot_be_read_says_why(self):
        self.add(url="https://example.org/a", rights="on")
        with mock.patch.object(fetch, "fetch", side_effect=fetch.FetchError("That page is too large.")):
            job, _ = self.run_job()
        self.assertEqual((job.status, job.message), (DraftJob.Status.FAILED, "That page is too large."))
        self.assertContains(self.client.get(reverse("course", args=[self.course.pk])), "too large")

    def test_only_the_creator_can_add(self):
        self.client.force_login(self.student)
        self.assertEqual(self.add(title="x").status_code, 404)


class TitleTests(DraftingTestCase):
    def test_a_marked_up_title_is_taken_as_written(self):
        document = Document()
        document.add_heading("Introduction to Excel and R", level=0)
        document.add_paragraph("Body text.")
        saved = BytesIO()
        document.save(saved)
        slides = Presentation()
        slides.slides.add_slide(slides.slide_layouts[0]).shapes.title.text = "Stationary Waves"
        shown = BytesIO()
        slides.save(shown)
        for data, kind, title in (
            (saved.getvalue(), "docx", "Introduction to Excel and R"),
            (shown.getvalue(), "pptx", "Stationary Waves"),
            (b"<title>x | Site</title><h1>4. More Control Flow Tools<a>\xc2\xb6</a></h1>", "html",
             "More Control Flow Tools"),
            (b"<title>Standing wave - Wikipedia</title>", "html", "Standing wave"),
            (b"---\nauthor: A\n---\n# Loops in **R**\n\ntext", "md", "Loops in R"),
        ):
            self.assertEqual(titles.find(data, kind), title)

    def test_nothing_is_guessed(self):
        for data, kind in ((b"First line\n# Later heading", "md"), (b"<title>Home</title>", "html"),
                           (b"Introduction", "txt"), (b"not a zip", "docx")):
            self.assertEqual(titles.find(data, kind), "")

    def test_the_documents_title_wins_over_the_models(self):
        self.client.post(reverse("block_new", args=[self.course.pk]), {
            "material": SimpleUploadedFile("a.md", f"# My Own Heading\n\n{MATERIAL}".encode()), "rights": "on"})
        self.run_job(GOOD)
        self.assertEqual(self.course.blocks.order_by("pk").last().title, "My Own Heading")


class WebPageTests(DraftingTestCase):
    def test_a_ban_on_another_crawler_is_not_taken_for_ours(self):
        rules = b"User-agent: Fetch\nDisallow: /\n\nUser-agent: *\nDisallow: /private/\n"
        with mock.patch.object(fetch, "_download", return_value=(200, rules, "text/plain", "u")):
            self.assertTrue(fetch._robots_allow("https://example.org/page"))
            self.assertFalse(fetch._robots_allow("https://example.org/private/page"))

    def test_the_content_is_kept_with_its_code_and_maths(self):
        text = extract(PAGE, "html").text
        self.assertIn("```r\nfor (i in 1:3) {\n  print(i)\n}\n```", text)
        self.assertIn("$v = f\\lambda$", text)
        for furniture in ("Menu words", "Small print", "secret"):
            self.assertNotIn(furniture, text)

    def test_latex_held_on_the_equation_is_read_once(self):
        page = (
            "<p>" + "word " * 60 + "</p>"
            + """<math data-mw='{"body":{"extsrc":"y = a\\\\sin x"}}'><mi>y</mi></math>"""
            + '<math alttext="E=mc^2"><semantics><mi>E</mi><annotation encoding="application/x-tex">E=mc^2'
            + "</annotation></semantics></math>"
        ).encode()
        text = extract(page, "html").text
        self.assertIn("$y = a\\sin x$", text)
        self.assertEqual(text.count("E=mc^2"), 1)
        self.assertEqual(text.count("$"), 4)

    def test_only_public_https_addresses_are_read(self):
        for url in ("http://example.org/", "https://user@example.org/", "https://example.org:8443/",
                    "file:///etc/passwd", "https://[bad"):
            with self.assertRaises(fetch.FetchError):
                fetch.check_address(url)
        for address in ("127.0.0.1", "10.0.0.5", "172.18.0.2", "169.254.169.254", "100.64.0.1", "::1",
                        "::ffff:127.0.0.1", "fd00::1"):
            found = [(None, None, None, "", (address, 443))]
            with mock.patch("socket.getaddrinfo", return_value=found), self.assertRaises(fetch.FetchError):
                fetch.public_address("sneaky.example")

    def test_a_redirect_to_a_private_address_is_refused(self):
        from email.message import Message
        from urllib.error import HTTPError

        headers = Message()
        headers["Location"] = "https://inside.example/"
        names = {"outside.example": "93.184.216.34", "inside.example": "10.0.0.1"}
        resolve = lambda host, *a, **k: [(None, None, None, "", (names[host], 443))]
        moved = HTTPError("u", 302, "Found", headers, None)
        with mock.patch("socket.getaddrinfo", resolve), mock.patch.object(fetch, "_open", side_effect=moved) as opened:
            with self.assertRaisesMessage(fetch.FetchError, "not a public one"):
                fetch._download("https://outside.example/", 1000)
        self.assertEqual(opened.call_count, 1)
