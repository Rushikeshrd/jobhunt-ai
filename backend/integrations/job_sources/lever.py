"""Lever Postings API: published postings are public and need no key.

https://github.com/lever/postings-api
"""

from datetime import UTC, datetime

from .base import Collector, JobPosting, get_json, guess_work_mode, html_to_text, positive_int, tidy_text

WORK_MODES = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}
PERIODS = {"per-year-salary": "year", "per-month-salary": "month", "per-hour-wage": "hour"}
# Lever gives the country as a code, often without naming it in the location.
COUNTRIES = {
    "IN": "India", "US": "United States", "GB": "United Kingdom", "SG": "Singapore", "AE": "United Arab Emirates",
    "DE": "Germany", "CA": "Canada", "AU": "Australia", "NL": "Netherlands", "IE": "Ireland",
}  # fmt: skip


class LeverCollector(Collector):
    key = "lever"
    label = "Lever"

    def fetch(self):
        board = self.config["board"]
        data = get_json(
            f"https://api.lever.co/v0/postings/{board}",
            self.label,
            params={"mode": "json"},
            not_found=f'Lever has no public job board named "{board}".',
        )
        yield from self.parse_all(data)

    def parse(self, item):
        categories = item.get("categories") or {}
        places = categories.get("allLocations") or [categories.get("location")]
        location = "; ".join(place for place in places if place)
        country = COUNTRIES.get(item.get("country"), "")
        if country and country.lower() not in location.lower():
            location = f"{location}, {country}" if location else country

        sections = [item.get("descriptionPlain") or ""]
        for section in item.get("lists") or []:
            sections.append(f"{section.get('text') or ''}\n{html_to_text(section.get('content') or '')}")
        sections.append(item.get("additionalPlain") or "")

        posting = JobPosting(
            external_id=item["id"],
            title=item["text"].strip(),
            company=self.config["company"],
            url=item["hostedUrl"],
            description=tidy_text("\n\n".join(sections)),
            location=location,
            work_mode=WORK_MODES.get(item.get("workplaceType"), "") or guess_work_mode(location),
            posted_at=datetime.fromtimestamp(item["createdAt"] / 1000, UTC) if item.get("createdAt") else None,
        )
        salary = item.get("salaryRange") or {}
        posting.salary_min, posting.salary_max = positive_int(salary.get("min")), positive_int(salary.get("max"))
        if posting.salary_min or posting.salary_max:  # Some companies publish 0 to 0.
            posting.salary_currency = salary.get("currency") or ""
            posting.salary_period = PERIODS.get(salary.get("interval"), "")
        return posting
