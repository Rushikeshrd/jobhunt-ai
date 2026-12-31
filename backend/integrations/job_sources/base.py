import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from html import unescape
from html.parser import HTMLParser

import requests

logger = logging.getLogger(__name__)

USER_AGENT = "job-collector/1.0"
TIMEOUT = (5, 30)  # Seconds to connect, seconds between bytes.
MAX_RESPONSE_BYTES = 25 * 1024 * 1024

# Career sites want a country's name or its three-letter code.
COUNTRIES = {
    "IN": ("India", "IND"),
    "US": ("United States", "USA"),
    "GB": ("United Kingdom", "GBR"),
    "CA": ("Canada", "CAN"),
    "DE": ("Germany", "DEU"),
    "IE": ("Ireland", "IRL"),
    "NL": ("Netherlands", "NLD"),
    "PL": ("Poland", "POL"),
    "SG": ("Singapore", "SGP"),
    "AU": ("Australia", "AUS"),
}


class SourceError(Exception):
    """A source could not be read. The message is safe to show to the user."""


class NotFound(SourceError):
    """The board or job does not exist."""


@dataclass
class JobPosting:
    """One opening in the common format every collector produces. Unknown values stay empty."""

    external_id: str
    title: str
    company: str
    url: str
    description: str = ""
    location: str = ""
    work_mode: str = ""
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str = ""
    salary_period: str = ""
    posted_at: datetime | None = None
    expires_at: datetime | None = None


class Collector:
    key = ""
    label = ""
    min_interval_seconds = 120
    # Company boards list every open job, so a job that disappears is closed.
    # Search-based aggregators return only a sample, so absence means nothing.
    is_complete = True
    # What complete() fills in. It is read once for each job, and again only if the title changes.
    detail_fields = ()

    def __init__(self, config):
        self.config = config
        self.skipped = 0
        self.is_partial = False  # Set when a board has too many jobs to read them all.

    def fetch(self):
        """Yield JobPosting objects. May raise SourceError part-way through."""
        raise NotImplementedError

    def parse(self, item):
        raise NotImplementedError

    def check(self):
        """Raise SourceError if the configured board does not exist."""
        next(iter(self.fetch()), None)

    def complete(self, posting):
        """Add details that need another request, for a job that passed the filters. False drops the job.

        Several jobs may be completed at the same time, so changes to the collector need a lock.
        """
        return True

    def parse_all(self, items):
        if not isinstance(items, list):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        for item in items:
            try:
                posting = self.parse(item)
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                logger.exception("Could not read a posting from %s", self.label)
                self.skipped += 1
                continue
            if posting:
                yield posting


def country_name(code):
    if code not in COUNTRIES:
        raise SourceError(f"This source cannot search in {code}. Use one of {', '.join(COUNTRIES)}.")
    return COUNTRIES[code][0]


def get_json(url, label, params=None, not_found=None, body=None):
    """Read JSON. With a body, the request is a POST."""
    send, extra = (requests.get, {}) if body is None else (requests.post, {"json": body})
    try:
        with send(
            url,
            **extra,
            params=params,
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code in (404, 422) and not_found:
                raise NotFound(not_found)
            if response.status_code == 429:
                raise SourceError(f"{label} is limiting requests. Try again later.")
            if response.status_code != 200:
                raise SourceError(f"{label} returned an error (HTTP {response.status_code}).")
            body = bytearray()
            for chunk in response.iter_content(65536):
                body += chunk
                if len(body) > MAX_RESPONSE_BYTES:
                    raise SourceError(f"{label} returned too much data.")
        return json.loads(body)
    except requests.Timeout as exc:
        raise SourceError(f"{label} took too long to respond.") from exc
    except requests.RequestException as exc:
        raise SourceError(f"Could not connect to {label}.") from exc
    except ValueError as exc:
        raise SourceError(f"{label} returned data in an unexpected format.") from exc


class _TextExtractor(HTMLParser):
    BLOCKS = {"p", "div", "br", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "table"}
    HIDDEN = {"script", "style"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n• " if tag == "li" else "\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag != "br":  # One line break, not two.
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            # Line breaks inside HTML text are only spaces.
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(html, escaped=False):
    """Plain text with line breaks and bullets. Storing text avoids rendering outside HTML."""
    parser = _TextExtractor()
    parser.feed(unescape(html) if escaped else html)
    parser.close()
    return tidy_text("".join(parser.parts))


def tidy_text(text):
    text = text.replace("\x00", "").replace("\xa0", " ").replace("\r", "")
    text = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))
    text = re.sub(r"•\s*\n+\s*", "• ", text)  # <li><p>text</p></li>
    text = re.sub(r"(^• [^\n]*)\n{2,}(?=• )", r"\1\n", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def guess_work_mode(location):
    """Only from words in the location itself; otherwise unknown."""
    lowered = location.lower()
    if "hybrid" in lowered:
        return "hybrid"
    return "remote" if "remote" in lowered else ""


def positive_int(value):
    return round(float(value)) if value and float(value) > 0 else None
