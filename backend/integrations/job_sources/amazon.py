"""Amazon's own job search, amazon.jobs. No key is needed, and its robots.txt allows the search."""

from datetime import UTC, datetime

from .base import COUNTRIES, Collector, JobPosting, SourceError, country_name, get_json, guess_work_mode, html_to_text

PAGE_SIZE = 100
MAX_JOBS = 2000
SECTIONS = (
    ("", "description"),
    ("Basic qualifications", "basic_qualifications"),
    ("Preferred qualifications", "preferred_qualifications"),
)


class AmazonCollector(Collector):
    key = "amazon"
    label = "Amazon"
    min_interval_seconds = 1800

    def fetch(self):
        for query in self.config["queries"]:
            offset = total = 0
            while offset == 0 or offset < min(total, MAX_JOBS):
                page = self._page(query, offset)
                total = page["hits"]
                self.is_partial = self.is_partial or total > MAX_JOBS
                yield from self.parse_all(page.get("jobs"))
                offset += PAGE_SIZE

    def _page(self, query, offset):
        params = {"base_query": query, "result_limit": PAGE_SIZE, "offset": offset, "sort": "recent"}
        if country := self.config.get("country"):
            country_name(country)  # Explains when the country is not supported.
            params["normalized_country_code[]"] = COUNTRIES[country][1]
        data = get_json("https://www.amazon.jobs/en/search.json", self.label, params=params)
        if not isinstance(data, dict) or not isinstance(data.get("hits"), int):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data

    def parse(self, item):
        location = item.get("normalized_location") or item.get("location") or ""
        for name, code in COUNTRIES.values():
            location = location.removesuffix(f", {code}") + (f", {name}" if location.endswith(f", {code}") else "")
        texts = [(title, html_to_text(item.get(name) or "")) for title, name in SECTIONS]
        posted = item.get("posted_date")
        return JobPosting(
            external_id=item["id_icims"],
            title=item["title"].strip(),
            company="Amazon",
            url=f"https://www.amazon.jobs{item['job_path']}",
            description="\n\n".join(f"{title}\n{text}".strip() for title, text in texts if text),
            location=location,
            work_mode=guess_work_mode(location),
            posted_at=datetime.strptime(" ".join(posted.split()), "%B %d, %Y").replace(tzinfo=UTC) if posted else None,
        )
