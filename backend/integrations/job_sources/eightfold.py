"""Career sites hosted by Eightfold. Their robots.txt allows this address, which the public career page uses; no key is needed."""

import time
from datetime import UTC, datetime
from threading import Lock

from .base import Collector, JobPosting, NotFound, SourceError, country_name, get_json, guess_work_mode, html_to_text

PAGE_SIZE = 10  # Fixed by Eightfold.
MAX_JOBS = 20  # The newest ones.
# Eightfold refuses more than about five requests in a short time, however they are spaced.
SECONDS_BETWEEN_REQUESTS = 3
MAX_DETAILS = 3


class EightfoldCollector(Collector):
    key = "eightfold"
    label = "Eightfold"
    min_interval_seconds = 3600
    detail_fields = ("description",)

    def __init__(self, config):
        super().__init__(config)
        self.lock = Lock()
        self.next_request = 0
        self.details_left = MAX_DETAILS

    def check(self):
        if not self._page(0, country="")["count"]:
            raise SourceError(f'Eightfold shows no open jobs for "{self.config["board"]}". Check the name.')

    def fetch(self):
        offset = total = 0
        while offset == 0 or offset < min(total, MAX_JOBS):
            page = self._page(offset, self.config.get("country", ""))
            total = page["count"]
            self.is_partial = total > MAX_JOBS
            yield from self.parse_all(page.get("positions"))
            offset += PAGE_SIZE

    def _page(self, offset, country):
        location = country_name(country) if country else ""
        data = self._get("search", query=self.config.get("search", ""), location=location, start=offset, sort_by="timestamp")
        if not isinstance(data.get("count"), int):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data

    def _get(self, path, **params):
        board = self.config["board"].lower()
        with self.lock:
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + SECONDS_BETWEEN_REQUESTS
        data = get_json(
            f"https://{board}.eightfold.ai/api/pcsx/{path}",
            self.label,
            params={"domain": f"{board}.com"} | params,
            not_found=f'Eightfold has no public career site named "{board}".',
        )
        if not isinstance(data, dict) or not isinstance(data.get("data"), dict):
            raise SourceError(f"{self.label} returned data in an unexpected format.")
        return data["data"]

    def parse(self, item):
        option = (item.get("workLocationOption") or "").lower()
        return JobPosting(
            external_id=str(item["id"]),
            title=item["name"].strip(),
            company=self.config["company"],
            url=f"https://{self.config['board'].lower()}.eightfold.ai/careers/job/{item['id']}",
            location="; ".join(item.get("locations") or []),
            work_mode="onsite" if option == "onsite" else guess_work_mode(option),
            posted_at=datetime.fromtimestamp(item["postedTs"], UTC) if item.get("postedTs") else None,
        )

    def complete(self, posting):
        """Read the description. Jobs past the limit are stored without one, and get it next time."""
        with self.lock:
            self.details_left -= 1
            if self.details_left < 0:
                return True
        try:
            detail = self._get("position_details", position_id=posting.external_id, hl="en")
        except NotFound:
            return False
        posting.description = html_to_text(detail.get("jobDescription") or "")
        return True
