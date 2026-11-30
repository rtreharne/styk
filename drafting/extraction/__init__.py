"""Turn an uploaded file, held in memory, into text with code kept as fenced blocks.

Nothing here writes to disk or logs any of the content.
"""

import io
import logging
import zipfile
from dataclasses import dataclass, field

from drafting.extraction import office, pdf, plain, titles, web

# Parser warnings can quote the document.
for _name in ("pdfminer", "pdfplumber"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)

# Keeps the prompt well under 100,000 tokens, where the model's price rises.
MAX_TEXT_BYTES = 90_000
MIN_WORDS = 50
MAX_UNZIPPED_BYTES = 150 * 1024 * 1024

READERS = {
    "pdf": pdf.read,
    "docx": office.read_docx,
    "pptx": office.read_pptx,
    "txt": plain.read,
    "md": plain.read,
}


# Reached only by web address: saved web pages are not among the files offered for upload.
PAGE_READERS = {"html": web.read}


class ExtractionError(Exception):
    """The message is shown to the creator, so it must never include file content."""


@dataclass
class Extracted:
    text: str
    warnings: list = field(default_factory=list)
    # The document's own title, where it plainly has one.
    title: str = ""


def extract(data, kind):
    if kind in ("docx", "pptx"):
        _check_zip(data)
    try:
        text, warnings = (READERS | PAGE_READERS)[kind](data)
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError("The file could not be read. Check that it opens and is not password protected.") from None
    if len(text.split()) < MIN_WORDS:
        raise ExtractionError("Hardly any text was found. Scanned pages and pictures of text cannot be read.")
    if len(text.encode()) > MAX_TEXT_BYTES:
        raise ExtractionError("This is too long for one block. Split it into smaller files, one per block.")
    return Extracted(text, warnings, titles.find(data, kind))


def _check_zip(data):
    """Office files are zip archives; refuse one that would expand enormously."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED_BYTES:
                raise ExtractionError("The file is too large once unpacked.")
    except zipfile.BadZipFile:
        raise ExtractionError("The file could not be read. Check that it opens and is not password protected.") from None
