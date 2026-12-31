"""Rippling job boards. This is the public address behind ats.rippling.com; no key is needed."""

from datetime import datetime

from .base import Collector, JobPosting, NotFound, SourceError, get_json, guess_work_mode, html_to_text


class RipplingCollector(Collector):
    key = "rippling"
    label = "Rippling"
    min_interval_seconds = 1800
    detail_fields = ("description", "location", "work_mode", "posted_at")

    def fetch(self):
        # A job in several places is listed once for each of them.
        yield from self.parse_all(
            get_json(self._url(), self.label, not_found=f'Rippling has no public job board named "{self.config["board"]}".')
        )

    def _url(self, job_id=""):
        return f"https://api.rippling.com/platform/api/ats/v1/board/{self.config['board']}/jobs/{job_id}".rstrip("/")

    def parse(self, item):
        location = (item.get("workLocation") or {}).get("label") or ""
        return JobPosting(
            external_id=item["uuid"],
            title=item["name"].strip(),
            company=self.config["company"],
            url=item["url"],
            location=location,
            work_mode=guess_work_mode(location),
        )

    def complete(self, posting):
        try:
            detail = get_json(self._url(posting.external_id), self.label, not_found="This job has just closed.")
        except NotFound:
            return False
        if not isinstance(detail, dict):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        texts = detail.get("description") or {}
        posting.description = "\n\n".join(html_to_text(texts[name]) for name in ("role", "company") if texts.get(name))
        posting.location = "; ".join(detail.get("workLocations") or []) or posting.location
        posting.work_mode = guess_work_mode(posting.location)
        if detail.get("createdOn"):
            posting.posted_at = datetime.fromisoformat(detail["createdOn"])
        return True
