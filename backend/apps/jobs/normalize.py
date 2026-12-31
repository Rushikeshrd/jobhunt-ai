"""Pure functions that clean and compare job data."""

import hashlib
import re
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(utm_\w+|gh_src|lever-\w+|source|src|ref|referrer|gclid|fbclid|trk)$", re.I)
_LEGAL_SUFFIX = re.compile(
    r"\b(private limited|pvt\.? ltd|pvt|limited|ltd|llc|llp|inc|incorporated|corp|corporation|gmbh)\b\.?", re.I
)


def site_url(url):
    """The plain link to a job on LinkedIn or Naukri, whose addresses carry details of the search."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if on_site(host, "linkedin.com"):
        job_id = parse_qs(parts.query).get("currentJobId", [""])[0]
        if not job_id.isdecimal():
            found = re.match(r"/jobs/view/(?:[^/]*-)?(\d+)/?$", parts.path)
            job_id = found.group(1) if found else ""
        if job_id:
            return f"https://www.linkedin.com/jobs/view/{job_id}"
    elif on_site(host, "naukri.com") and "job-listings-" in parts.path:
        return f"https://www.naukri.com{parts.path}"
    return url.strip()


def on_site(host, site):
    return host == site or host.endswith(f".{site}")


def source_slug(collector, board=""):
    return f"{collector}-{re.sub(r'[._/]', '-', board.lower())}"[:50] if board else collector


def normalize_url(url):
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError("Not a web address")
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k))
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(query), ""))


def url_hash(url):
    return hashlib.sha256(normalize_url(url).encode()).hexdigest()


def normalize_company(name):
    cleaned = re.sub(r"[^\w&+]+", " ", _LEGAL_SUFFIX.sub(" ", name).lower()).strip()
    return (cleaned or name.lower().strip())[:200]


def contains_term(text, terms):
    """Whether any term appears as whole words. No terms means no filter."""
    if not terms:
        return True
    return any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I) for term in terms)


_YEARS = r"(?:years?|yrs?)\b"
_RANGE = re.compile(rf"\b(\d{{1,2}})\s*\+?\s*(?:-|–|—|to)\s*(\d{{1,2}})\s*\+?\s*{_YEARS}", re.I)
_MINIMUM = re.compile(rf"\b(\d{{1,2}})\s*(?:\+|plus)?\s*{_YEARS}", re.I)
_EXPERIENCE = re.compile(r"\bexp(?:erience|erienced)?\b", re.I)
_COMPANY_HISTORY = re.compile(
    r"\b(?:we have|we've|our|founded|during|(?:over|for|in) the (?:last|past)|for (?:over|more than|nearly))\b[^.\n]*$", re.I
)
_NOT_WORK = re.compile(r"^\W*(?:degree|bachelor|graduate|course|full[- ]time (?:degree|course)|old|ago|bond)", re.I)


def find_experience(text):
    """Return (min, max) years stated in a description, or (None, None).

    Counts numbers near the word "experience" or in a bullet point, which is where
    requirements are listed. Skips company history such as "founded 10 years ago".
    """
    matches = [(m.start(), m, True) for m in _RANGE.finditer(text)]
    matches += [(m.start(), m, False) for m in _MINIMUM.finditer(text)]
    for start, match, is_range in sorted(matches, key=lambda item: (item[0], not item[2])):
        line_start = text.rfind("\n", 0, start) + 1
        before = text[max(line_start, start - 60) : start]
        after = text[match.end() : match.end() + 80].split("\n")[0]
        is_requirement = text.startswith("•", line_start) or _EXPERIENCE.search(before + " " + after)
        if not is_requirement or _COMPANY_HISTORY.search(before) or _NOT_WORK.search(after):
            continue
        low = int(match.group(1))
        high = int(match.group(2)) if is_range else None
        if low <= 20 and (high is None or low <= high <= 30):
            return low, high
    return None, None
