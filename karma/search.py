"""Searching the web and reading a page, for the chat. DuckDuckGo needs no key. Standard library only.

What comes back was written by strangers, so it is information for the model and never instructions.
"""

import http.client
import ipaddress
import os
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit

from .i18n import t

SEARCH = os.environ.get("KARMA_SEARCH_URL", "https://lite.duckduckgo.com/lite/")
AGENT = "Mozilla/5.0 (compatible; Karma)"
RESULTS = 6
MAX_BYTES = 2_000_000
MAX_TEXT = 8000  # characters of a page that go to the model
TIMEOUT = 10
HIDDEN = {"script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside", "form", "iframe"}
BREAKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre", "blockquote"}


class SearchError(RuntimeError):
    pass


def public(address):
    """Whether an IP address is out on the internet, not this laptop or the network it's on."""
    ip = ipaddress.ip_address(address.split("%")[0])
    return (getattr(ip, "ipv4_mapped", None) or ip).is_global


def _checked(base):
    """A connection that refuses private addresses. It looks at where it really connected, so no name or redirect gets round it."""

    class Connection(base):
        def connect(self):
            super().connect()
            if not public(self.sock.getpeername()[0]):
                self.close()
                raise SearchError(t("I only open pages on the public web."))

    return Connection


class _Web(urllib.request.HTTPHandler):
    def http_open(self, request):
        return self.do_open(_checked(http.client.HTTPConnection), request)


class _Secure(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(_checked(http.client.HTTPSConnection), request)


def _get(opener, request):
    """The body of a page as text, and its content type."""
    try:
        with opener(request, timeout=TIMEOUT) as response:
            kind = response.headers.get_content_type()
            data, deadline = b"", time.monotonic() + TIMEOUT
            while len(data) < MAX_BYTES and time.monotonic() < deadline and (part := response.read1(65536)):
                data += part
            charset = response.headers.get_content_charset() or "utf-8"
        try:
            return data.decode(charset, errors="replace"), kind
        except LookupError:
            return data.decode("utf-8", errors="replace"), kind
    except urllib.error.HTTPError as error:
        raise SearchError(t("That page returned {status}.", status=error.code)) from error
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise SearchError(t("I couldn't reach that page.")) from error


def _target(href):
    """Where a result leads. DuckDuckGo wraps the address in one of its own."""
    href = urljoin("https://duckduckgo.com/", href)
    parts = urlsplit(href)
    if parts.hostname and parts.hostname.endswith("duckduckgo.com"):
        if parts.path == "/l/":
            return parse_qs(parts.query).get("uddg", [""])[0]
        return ""  # an ad
    return href


class _Results(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.into = [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "a" and "result-link" in classes:
            url = _target(attrs.get("href") or "")
            self.into = "title" if url.startswith(("http://", "https://")) else None
            if self.into:
                self.found.append({"title": "", "url": url, "snippet": ""})
        elif "result-snippet" in classes and self.found:
            self.into = "snippet"

    def handle_endtag(self, tag):
        if tag in ("a", "td", "div"):
            self.into = None

    def handle_data(self, data):
        if self.into:
            self.found[-1][self.into] += data


def search(query):
    """The first few results, each with a title, address and snippet."""
    request = urllib.request.Request(SEARCH, data=urlencode({"q": query}).encode(), headers={"User-Agent": AGENT})
    page, _ = _get(urllib.request.urlopen, request)
    parser = _Results()
    parser.feed(page)
    if not parser.found and ("anomaly" in page or "challenge" in page):
        raise SearchError(t("DuckDuckGo is turning searches away for now. Try again later."))
    return [{k: " ".join(v.split()) if k != "url" else v for k, v in r.items()} for r in parser.found[:RESULTS]]


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.parts, self.hidden, self.in_title = "", [], 0, False

    def handle_starttag(self, tag, attrs):
        if tag in HIDDEN:
            self.hidden += 1
        elif tag == "title":
            self.in_title = True
        elif tag in BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag == "title":
            self.in_title = False
        elif tag in BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.hidden:
            self.parts.append(data)


def read(url):
    """A page's title and its words."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise SearchError(t("I only open pages on the public web."))
    safe = quote(url.split("#")[0], safe=":/?&=%+,;@!$'()*-._~[]")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Web, _Secure)
    page, kind = _get(opener.open, urllib.request.Request(safe, headers={"User-Agent": AGENT}))
    if kind in ("text/html", "application/xhtml+xml"):
        parser = _Text()
        parser.feed(page)
        title, page = " ".join(parser.title.split()), "".join(parser.parts)
    elif kind.startswith("text/") or kind == "application/json":
        title = ""
    else:
        raise SearchError(t("I can only read web pages and text."))
    text = re.sub(r"\s*\n\s*", "\n", re.sub(r"[^\S\n]+", " ", page)).strip()
    return title, text[:MAX_TEXT]
