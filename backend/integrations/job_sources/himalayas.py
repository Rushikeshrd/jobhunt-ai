"""Himalayas remote jobs API: free, no key needed.

https://himalayas.app/api. Its terms require using the application link unchanged,
showing Himalayas as the source, not redistributing jobs, and removing expired jobs.
"""

import time
from datetime import UTC, datetime

from .base import Collector, JobPosting, get_json, html_to_text, positive_int

PAGES_PER_QUERY = 2
PAUSE_SECONDS = 1
PERIODS = {"annual": "year", "yearly": "year", "monthly": "month", "weekly": "week", "daily": "day", "hourly": "hour"}


class HimalayasCollector(Collector):
    key = "himalayas"
    label = "Himalayas"
    min_interval_seconds = 3600  # Responses are cached for an hour or more.
    is_complete = False

    def fetch(self):
        first = True
        for query in self.config["queries"]:
            for page in range(1, PAGES_PER_QUERY + 1):
                if not first:
                    time.sleep(PAUSE_SECONDS)
                first = False
                params = {"q": query, "sort": "recent", "ai_training": "hide", "page": page}
                if self.config.get("country"):
                    params["country"] = self.config["country"]
                data = get_json("https://himalayas.app/jobs/api/search", self.label, params=params)
                items = data.get("jobs") if isinstance(data, dict) else None
                yield from self.parse_all(items)
                if len(items) < 20:
                    break

    def parse(self, item):
        posting = JobPosting(
            external_id=item["guid"],
            title=item["title"].strip(),
            company=item["companyName"].strip(),
            url=item["applicationLink"],
            description=html_to_text(item.get("description") or ""),
            location=self._location(item.get("locationRestrictions") or []),
            work_mode="remote",
            salary_min=positive_int(item.get("minSalary")),
            salary_max=positive_int(item.get("maxSalary")),
            posted_at=_from_timestamp(item.get("pubDate")),
            expires_at=_from_timestamp(item.get("expiryDate")),
        )
        if posting.salary_min or posting.salary_max:
            posting.salary_currency = item.get("currency") or ""
            posting.salary_period = PERIODS.get(item.get("salaryPeriod"), "")
        return posting

    @staticmethod
    def _location(countries):
        if not countries:
            return "Remote, worldwide"
        if len(countries) <= 3:
            return f"Remote, {', '.join(countries)}"
        shown = "India" if "India" in countries else countries[0]
        return f"Remote, {shown} and {len(countries) - 1} other countries"


def _from_timestamp(value):
    return datetime.fromtimestamp(int(value), UTC) if value else None
