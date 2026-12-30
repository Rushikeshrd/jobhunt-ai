"""Greenhouse Job Board API: public, no key needed for reading.

https://developers.greenhouse.io/job-board.html
"""

from datetime import datetime

from .base import Collector, JobPosting, get_json, guess_work_mode, html_to_text


class GreenhouseCollector(Collector):
    key = "greenhouse"
    label = "Greenhouse"

    def fetch(self):
        board = self.config["board"]
        data = get_json(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
            self.label,
            params={"content": "true", "pay_transparency": "true"},
            not_found=f'Greenhouse has no public job board named "{board}".',
        )
        yield from self.parse_all(data.get("jobs") if isinstance(data, dict) else None)

    def parse(self, item):
        location = (item.get("location") or {}).get("name") or ""
        posted = item.get("first_published")
        posting = JobPosting(
            external_id=str(item["id"]),
            title=item["title"].strip(),
            company=self.config["company"],
            url=item["absolute_url"],
            description=html_to_text(item.get("content") or "", escaped=True),
            location=location,
            work_mode=guess_work_mode(location),
            posted_at=datetime.fromisoformat(posted) if posted else None,
        )
        ranges = item.get("pay_input_ranges") or []
        if len(ranges) == 1:  # Several ranges differ by region, so none can be chosen safely.
            posting.salary_min = _from_cents(ranges[0].get("min_cents"))
            posting.salary_max = _from_cents(ranges[0].get("max_cents"))
            posting.salary_currency = ranges[0].get("currency_type") or ""
        return posting


def _from_cents(value):
    return round(value / 100) if value else None
