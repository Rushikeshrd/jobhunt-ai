"""Career sites hosted by Workday. These are the requests the public career page itself makes; no key is needed."""

import re
from datetime import UTC, datetime

from .base import Collector, JobPosting, NotFound, SourceError, get_json, guess_work_mode, html_to_text

PAGE_SIZE = 20  # Workday refuses more.
MAX_JOBS = 1000
SAMPLE = 200


class WorkdayCollector(Collector):
    key = "workday"
    label = "Workday"
    min_interval_seconds = 1800
    detail_fields = ("description", "location", "work_mode", "posted_at")

    def __init__(self, config):
        super().__init__(config)
        self.host, self.site = config["board"].split("/")
        self.host += ".myworkdayjobs.com"
        self.place = ""

    def check(self):
        self._page({}, 0)

    def fetch(self):
        first = self._page({}, 0)
        facets, self.place = self._location_facets(first.get("facets") or [])
        if facets:
            first = self._page(facets, 0)
        total = first["total"]  # Later pages report 0.
        if total > MAX_JOBS:
            self.is_partial = True
            total = SAMPLE
        yield from self.parse_all(first.get("jobPostings"))
        for offset in range(PAGE_SIZE, total, PAGE_SIZE):
            yield from self.parse_all(self._page(facets, offset).get("jobPostings"))

    def _location_facets(self, facets):
        """The site's own filter for the wanted locations, and the name of the best match.

        Reading only those jobs is faster, and finds jobs listed just as "2 Locations".
        """
        terms = self.config.get("locations")
        if not terms:
            return {}, ""
        wanted = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, terms))})(?!\w)", re.I)
        found = {}

        def walk(values, parameter):
            for value in values:
                name = value.get("facetParameter") or parameter
                if value.get("id") and wanted.search(value.get("descriptor") or ""):
                    found.setdefault(name, []).append(value)
                walk(value.get("values") or [], name)

        walk(facets, "")
        if not found:
            return {}, ""
        # A country covers every city, so it is preferred to a list of offices.
        name = max(found, key=lambda key: ("country" in key.lower(), sum(v.get("count") or 0 for v in found[key])))
        return {name: [value["id"] for value in found[name]]}, wanted.search(found[name][0]["descriptor"]).group()

    def _page(self, facets, offset):
        data = get_json(
            f"{self._api()}/jobs",
            self.label,
            body={"appliedFacets": facets, "limit": PAGE_SIZE, "offset": offset, "searchText": self.config.get("search", "")},
            not_found=f'Workday has no public career site at "{self.config["board"]}".',
        )
        if not isinstance(data, dict) or not isinstance(data.get("total"), int):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data

    def _api(self):
        return f"https://{self.host}/wday/cxs/{self.host.split('.')[0]}/{self.site}"

    def parse(self, item):
        if not item.get("externalPath"):
            return None  # Workday sometimes lists an empty entry.
        path = item["externalPath"]
        location = item.get("locationsText") or ""
        if not location or re.fullmatch(r"\d+ Locations", location):
            location = f"{self.place} ({location})" if self.place and location else self.place or location
        return JobPosting(
            external_id=path.rsplit("/", 1)[-1].rsplit("_", 1)[-1][:255],
            title=item["title"].strip(),
            company=self.config["company"],
            url=f"https://{self.host}/{self.site}{path}",
            location=location,
        )

    def complete(self, posting):
        path = posting.url.split(f"/{self.site}", 1)[1]
        try:
            data = get_json(f"{self._api()}{path}", self.label, not_found="This job has just closed.")
        except NotFound:
            return False
        detail = data.get("jobPostingInfo") if isinstance(data, dict) else None
        if not isinstance(detail, dict):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        posting.description = html_to_text(detail.get("jobDescription") or "")
        places = [detail.get("location"), *(detail.get("additionalLocations") or [])]
        location = "; ".join(dict.fromkeys(place for place in places if place)) or posting.location
        country = (detail.get("country") or {}).get("descriptor") or ""
        if country and country.lower() not in location.lower():
            location = f"{location}, {country}"
        posting.location = location
        remote = (detail.get("remoteType") or "").lower().replace("-", "").replace(" ", "")
        posting.work_mode = "onsite" if remote == "onsite" else guess_work_mode(remote) or guess_work_mode(location)
        if detail.get("startDate"):
            posting.posted_at = datetime.fromisoformat(detail["startDate"]).replace(tzinfo=UTC)
        return True
