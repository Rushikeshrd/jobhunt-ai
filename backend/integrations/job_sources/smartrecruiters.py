"""SmartRecruiters Posting API: published postings can be read without a key.

https://developers.smartrecruiters.com/docs/posting-api
"""

from datetime import datetime

from .base import Collector, JobPosting, NotFound, SourceError, get_json, html_to_text

PAGE_SIZE = 100
MAX_JOBS = 2000
SECTIONS = ("companyDescription", "jobDescription", "qualifications", "additionalInformation")


class SmartRecruitersCollector(Collector):
    key = "smartrecruiters"
    label = "SmartRecruiters"
    min_interval_seconds = 1800  # Each wanted job needs a request of its own.
    detail_fields = ("description",)

    def check(self):
        # An unknown company gets an empty list instead of an error.
        if not self._page(0, country="")["totalFound"]:
            raise SourceError(f'SmartRecruiters shows no open jobs for "{self.config["board"]}". Check the name.')

    def fetch(self):
        offset = total = 0
        while offset == 0 or offset < total:
            page = self._page(offset, self.config.get("country", ""))
            total = page["totalFound"]
            if total > MAX_JOBS:
                raise SourceError(f"This company has {total} open jobs. Set a country code to narrow them.")
            yield from self.parse_all(page.get("content"))
            offset += PAGE_SIZE

    def _page(self, offset, country):
        params = {"limit": PAGE_SIZE, "offset": offset}
        if country:
            params["country"] = country.lower()
        data = get_json(self._url(), self.label, params=params)
        if not isinstance(data, dict) or not isinstance(data.get("totalFound"), int):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data

    def _url(self, job_id=""):
        return f"https://api.smartrecruiters.com/v1/companies/{self.config['board']}/postings/{job_id}".rstrip("/")

    def parse(self, item):
        place = item.get("location") or {}
        parts = [part.strip() for part in (place.get("fullLocation") or "").split(",")]
        posted = item.get("releasedDate")
        return JobPosting(
            external_id=item["id"],
            title=item["name"].strip(),
            company=self.config["company"],
            url=f"https://jobs.smartrecruiters.com/{self.config['board']}/{item['id']}",
            location=", ".join(part for part in parts if part),
            work_mode="remote" if place.get("remote") else "hybrid" if place.get("hybrid") else "",
            posted_at=datetime.fromisoformat(posted) if posted else None,
        )

    def complete(self, posting):
        """The list has no descriptions, so they are read only for jobs that pass the filters."""
        try:
            detail = get_json(self._url(posting.external_id), self.label, not_found="This job has just closed.")
        except NotFound:
            return False
        sections = ((detail.get("jobAd") or {}).get("sections") or {}) if isinstance(detail, dict) else {}
        texts = []
        for name in SECTIONS:
            section = sections.get(name) or {}
            if section.get("text"):
                texts.append(f"{section.get('title') or ''}\n{html_to_text(section['text'])}".strip())
        posting.description = "\n\n".join(texts)
        return True
