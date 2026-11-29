"""Ask Print Scan Grade for answer sheets. No student data is sent: only a title, shapes and the key."""

import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30
NOT_SET_UP = "Answer sheets are not set up on this copy of STYK."
UNAVAILABLE = "Print Scan Grade could not be reached. Nothing has changed; please try again."


class PsgError(Exception):
    """The message is safe to show."""


def available():
    return bool(settings.PSG_API_URL and settings.PSG_API_TOKEN)


def _request(path, body=None):
    if not available():
        raise PsgError(NOT_SET_UP)
    headers = {"Authorization": f"Bearer {settings.PSG_API_TOKEN}", "User-Agent": "STYK"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urlopen(Request(settings.PSG_API_URL + path, data=data, headers=headers), timeout=TIMEOUT_SECONDS) as reply:
            return reply.read()
    except HTTPError as error:
        log.error("Print Scan Grade answered %s", error.code)
    except (URLError, OSError, ValueError) as error:
        log.error("Print Scan Grade not reached: %s", type(error).__name__)
    raise PsgError(UNAVAILABLE)


def create_sheet(title, choice_counts):
    reply = _request("/api/v1/sheets", {"title": title, "choice_counts": choice_counts})
    try:
        made = json.loads(reply)
        slug, url = str(made["slug"]), str(made["workspace_url"])
    except (ValueError, KeyError, TypeError):
        raise PsgError(UNAVAILABLE) from None
    if not slug.isalnum() or not url.startswith(("https://", "http://")):
        raise PsgError(UNAVAILABLE)
    return slug, url


def _pdf(data):
    if not data.startswith(b"%PDF-"):
        raise PsgError(UNAVAILABLE)
    return data


def answer_sheet(slug):
    return _pdf(_request(f"/api/v1/sheets/{slug}/answer-sheet.pdf"))


def answer_key(slug, answers):
    return _pdf(_request(f"/api/v1/sheets/{slug}/answer-key.pdf", {"answers": answers}))
