"""Career sites hosted by Oracle Recruiting. These are the requests the public career page itself makes; no key is needed."""

from datetime import UTC, datetime
from urllib.parse import quote

from .base import Collector, JobPosting, SourceError, country_name, get_json, html_to_text

PAGE_SIZE = 200
MAX_JOBS = 2000
WORK_MODES = {"ORA_HYBRID": "hybrid", "ORA_REMOTE": "remote", "ORA_ON_SITE": "onsite"}
SECTIONS = (
    ("", "ExternalDescriptionStr"),
    ("Responsibilities", "ExternalResponsibilitiesStr"),
    ("Qualifications", "ExternalQualificationsStr"),
)


class OracleCollector(Collector):
    key = "oracle"
    label = "Oracle Recruiting"
    min_interval_seconds = 1800
    detail_fields = ("description",)

    def __init__(self, config):
        super().__init__(config)
        host, self.site = config["board"].split("/")
        self.host = f"{host}.oraclecloud.com"

    def check(self):
        if not self._page(0, country="")["TotalJobsCount"]:
            raise SourceError(f'Oracle Recruiting shows no open jobs at "{self.config["board"]}". Check the address.')

    def fetch(self):
        offset = total = 0
        while offset == 0 or offset < min(total, MAX_JOBS):
            page = self._page(offset, self.config.get("country", ""))
            total = page["TotalJobsCount"]
            self.is_partial = total > MAX_JOBS
            yield from self.parse_all(page.get("requisitionList"))
            offset += PAGE_SIZE

    def _page(self, offset, country):
        finder = f"findReqs;siteNumber={self.site},limit={PAGE_SIZE},offset={offset},sortBy=POSTING_DATES_DESC"
        if country:
            finder += f",location={quote(country_name(country))}"
        data = self._get(f"recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder={finder}")
        if not isinstance(data.get("TotalJobsCount"), int):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data

    def _get(self, path):
        data = get_json(
            f"https://{self.host}/hcmRestApi/resources/latest/{path}",
            self.label,
            not_found=f'Oracle Recruiting has no public career site at "{self.config["board"]}".',
        )
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return items[0] if items else {}

    def parse(self, item):
        places = [item.get("PrimaryLocation"), *(place.get("Name") for place in item.get("secondaryLocations") or [])]
        posted = item.get("PostedDate")
        return JobPosting(
            external_id=str(item["Id"]),
            title=item["Title"].strip(),
            company=self.config["company"],
            url=f"https://{self.host}/hcmUI/CandidateExperience/en/sites/{self.site}/job/{item['Id']}",
            location="; ".join(dict.fromkeys(place for place in places if place)),
            work_mode=WORK_MODES.get(item.get("WorkplaceTypeCode"), ""),
            posted_at=datetime.fromisoformat(posted).replace(tzinfo=UTC) if posted else None,
        )

    def complete(self, posting):
        finder = f"ById;Id=%22{quote(posting.external_id)}%22,siteNumber={self.site}"
        detail = self._get(f"recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder={finder}")
        if not detail:
            return False  # Just closed.
        texts = [(title, html_to_text(detail.get(name) or "")) for title, name in SECTIONS]
        posting.description = "\n\n".join(f"{title}\n{text}".strip() for title, text in texts if text)
        return True
