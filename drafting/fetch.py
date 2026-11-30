"""Read one public web page for drafting: https only, public addresses only, size and time capped.

The address and what comes back are as private as an upload: never logged or stored, and no
error here quotes them.
"""

import http.client
import ipaddress
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.robotparser import RobotFileParser

from django.conf import settings

# Short on purpose: the robots.txt matcher counts a rule for any part of the name, so "STYKFetcher"
# was refused wherever a crawler called "Fetch" is.
AGENT_NAME = "STYK"
USER_AGENT = f"Mozilla/5.0 (compatible; {AGENT_NAME}/1.0)"
MOST_REDIRECTS = 3
SOCKET_SECONDS = 10
TOTAL_SECONDS = 30
TYPES = {
    "text/html": "html",
    "application/xhtml+xml": "html",
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/markdown": "md",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
}


class FetchError(Exception):
    """The message is shown to the creator."""


def public_address(host):
    """An address to connect to, only if every address for the name is on the public internet."""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except (socket.gaierror, UnicodeError):
        raise FetchError("That web address could not be found.") from None
    for text in found:
        address = ipaddress.ip_address(text.split("%")[0])
        if not address.is_global or address.is_multicast:
            raise FetchError("That web address is not a public one.")
    # IPv4 first: a container often has no IPv6 route.
    return sorted(found, key=lambda a: ":" in a)[0]


def check_address(url):
    """What can be told without going to the network."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        parts, port = None, None
    if not parts or parts.scheme != "https" or not parts.hostname or parts.username or port not in (None, 443):
        raise FetchError("Give a public web address that starts with https://")
    return parts


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _open(url, address):
    """Connect to the address already checked, still verifying the certificate for the name."""

    class Pinned(http.client.HTTPSConnection):
        def connect(self):
            sock = socket.create_connection((address, 443), self.timeout)
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)

    class Handler(urllib.request.HTTPSHandler):
        def https_open(self, request):
            return self.do_open(Pinned, request)

    # No proxy from the environment: it would go to a different address from the one checked.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Handler, _NoRedirect)
    return opener.open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=SOCKET_SECONDS)


def _download(url, max_bytes, allowed=lambda url: True):
    """(status, bytes, content type, final address). Every redirect is checked afresh."""
    deadline = time.monotonic() + TOTAL_SECONDS
    for _ in range(MOST_REDIRECTS + 1):
        url = url.split("#")[0]
        parts = check_address(url)
        address = public_address(parts.hostname)
        if not allowed(url):
            raise FetchError("That site asks not to be read by programs. Save the page and upload it instead.")
        try:
            with _open(url, address) as response:
                data = bytearray()
                while chunk := response.read1(65_536):
                    data += chunk
                    if len(data) > max_bytes:
                        raise FetchError("That page is too large.")
                    if time.monotonic() > deadline:
                        raise FetchError("That page took too long to arrive.")
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise FetchError("That page could not be read.")
                return 200, bytes(data), response.headers.get_content_type(), url
        except urllib.error.HTTPError as error:
            location = error.headers.get("Location")
            if error.code in (301, 302, 303, 307, 308) and location:
                url = urllib.parse.urljoin(url, location)
                continue
            return error.code, b"", "", url
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
            raise FetchError("That page could not be reached.") from None
    raise FetchError("That web address redirects too many times.")


def _robots_allow(url):
    parts = urllib.parse.urlsplit(url)
    try:
        status, data, _, _ = _download(f"https://{parts.netloc}/robots.txt", 500_000)
    except FetchError:
        return True
    if status != 200:
        return True
    rules = RobotFileParser()
    rules.parse(data.decode("utf-8", errors="replace").splitlines())
    return rules.can_fetch(AGENT_NAME, url)


def fetch(url):
    """(bytes, kind) of the page, where kind is one the extractors know."""
    status, data, content_type, final = _download(url, settings.UPLOAD_MAX_BYTES, allowed=_robots_allow)
    if status != 200:
        raise FetchError("That page could not be opened. Pages that need signing in cannot be read.")
    if data.startswith(b"%PDF-"):
        return data, "pdf"
    kind = TYPES.get(content_type)
    if kind == "txt" and urllib.parse.urlsplit(final).path.lower().endswith(".md"):
        kind = "md"
    if not kind:
        raise FetchError("That address is not a page or document STYK can read.")
    return data, kind
