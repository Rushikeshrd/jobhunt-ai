"""Ashby Job Postings API: public, no key needed.

https://developers.ashbyhq.com/docs/public-job-posting-api
"""

from datetime import datetime
from urllib.parse import quote

from .base import Collector, JobPosting, get_json, guess_work_mode, html_to_text, positive_int

WORK_MODES = {"Remote": "remote", "Hybrid": "hybrid", "OnSite": "onsite"}
PERIODS = {"1 YEAR": "year", "1 MONTH": "month", "1 WEEK": "week", "1 DAY": "day", "1 HOUR": "hour"}


class AshbyCollector(Collector):
    key = "ashby"
    label = "Ashby"

    def fetch(self):
        board = self.config["board"]
        data = get_json(
            f"https://api.ashbyhq.com/posting-api/job-board/{quote(board, safe='')}",
            self.label,
            params={"includeCompensation": "true"},
            not_found=f'Ashby has no public job board named "{board}".',
        )
        yield from self.parse_all(data.get("jobs") if isinstance(data, dict) else None)

    def parse(self, item):
        if item.get("isListed") is False:
            return None  # Meant only for people who were given the link.
        places = [_place(item), *map(_place, item.get("secondaryLocations") or [])]
        location = "; ".join(dict.fromkeys(place for place in places if place))
        posted = item.get("publishedAt")
        posting = JobPosting(
            external_id=item["id"],
            title=item["title"].strip(),
            company=self.config["company"],
            url=item["jobUrl"],
            description=html_to_text(item.get("descriptionHtml") or ""),
            location=location,
            work_mode=WORK_MODES.get(item.get("workplaceType"), "") or guess_work_mode(location),
            posted_at=datetime.fromisoformat(posted) if posted else None,
        )
        pay = item.get("compensation") or {}
        salaries = [c for c in pay.get("summaryComponents") or [] if c.get("compensationType") == "Salary"]
        # Several tiers differ by region or level, so none can be chosen safely.
        if len(salaries) == 1 and len(pay.get("compensationTiers") or []) <= 1:
            posting.salary_min = positive_int(salaries[0].get("minValue"))
            posting.salary_max = positive_int(salaries[0].get("maxValue"))
            if posting.salary_min or posting.salary_max:
                posting.salary_currency = salaries[0].get("currencyCode") or ""
                posting.salary_period = PERIODS.get(salaries[0].get("interval"), "")
        return posting


def _place(item):
    """The location name, with its country when the name leaves it out."""
    name = (item.get("location") or "").strip()
    country = ((item.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
    if country and country.lower() not in name.lower():
        return f"{name}, {country}" if name else country
    return name
