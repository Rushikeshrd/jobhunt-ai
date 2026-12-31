"""Reads the jobs out of LinkedIn's job alert emails. Nothing is requested from LinkedIn."""

import re
from dataclasses import dataclass
from email import message_from_bytes
from email.policy import default
from email.utils import parseaddr
from html.parser import HTMLParser

SENDER = "jobalerts-noreply@linkedin.com"
_JOB_LINK = re.compile(r"^https://(?:[a-z]+\.)?linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d+)(?:[/?#]|$)")
_WORK_MODE = re.compile(r"\s*\((Remote|Hybrid|On-site)\)$", re.I)


@dataclass
class AlertJob:
    url: str
    title: str
    company: str
    location: str
    work_mode: str


def read_alert(raw):
    """Jobs in one raw email. Empty if it is not a job alert or its layout is not understood."""
    message = message_from_bytes(raw, policy=default)
    if parseaddr(str(message["From"] or ""))[1].lower() != SENDER:
        return []
    body = message.get_body(preferencelist=("html",))
    if body is None:
        return []
    cards = _Cards()
    cards.feed(body.get_content())
    cards.close()
    return [job for job_id, texts in cards.texts.items() if (job := _read_card(job_id, texts))]


def _read_card(job_id, texts):
    """A card reads: title, "Company · Location (Remote)", then labels such as "Easy Apply"."""
    if len(texts) < 2 or " · " not in texts[1]:
        return None
    company, _, location = texts[1].rpartition(" · ")
    mode = _WORK_MODE.search(location)
    return AlertJob(
        # Only the number is kept: the email's own links can sign in to the user's LinkedIn account.
        url=f"https://www.linkedin.com/jobs/view/{job_id}",
        title=texts[0],
        company=company.strip(),
        location=_WORK_MODE.sub("", location).strip(),
        work_mode=mode.group(1).lower().replace("-", "") if mode else "",
    )


class _Cards(HTMLParser):
    """Collects the text blocks that follow links to each job."""

    INLINE = {"a", "b", "strong", "em", "i", "span", "img", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.texts = {}
        self.job_id = None
        self.block = ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._end_block()
            found = _JOB_LINK.match(dict(attrs).get("href") or "")
            self.job_id = found.group(1) if found else None
        elif tag not in self.INLINE:
            self._end_block()

    def handle_endtag(self, tag):
        if tag == "a" or tag not in self.INLINE:
            self._end_block()

    def handle_data(self, data):
        self.block += data

    def close(self):
        super().close()
        self._end_block()

    def _end_block(self):
        text = " ".join(self.block.split())
        self.block = ""
        if text and self.job_id:
            self.texts.setdefault(self.job_id, []).append(text)
