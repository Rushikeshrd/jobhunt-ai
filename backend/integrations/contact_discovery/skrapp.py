"""Skrapp. https://skrapp.io/api

Searching for people is free but shows no emails. Each email is then looked up for 1 credit, so a search
looks up only a few people. The free plan has 50 credits a month.
"""

import logging
from datetime import date

from .base import JOB_TITLES, ContactError, ContactProvider, FoundContact, distrust_other_domain, judge

logger = logging.getLogger(__name__)

URL = "https://api.skrapp.io/"
MAX_PEOPLE = 3  # Each one costs a credit and a request of up to 10 seconds.


class SkrappProvider(ContactProvider):
    key = "skrapp"
    label = "Skrapp"

    def search(self, domain, contact_type):
        response = self._request(
            "POST",
            "api/v3/people/search",
            params={"size": MAX_PEOPLE},
            json={"companyDomains": [domain], "leadTitles": JOB_TITLES[contact_type], "hasVerifiedEmail": True},
        )
        people = self._json(response).get("results")
        if not isinstance(people, list):
            raise self._unexpected()
        found = []
        for person in people[:MAX_PEOPLE]:
            name = (person.get("name") or {}).get("full") or ""
            profile = (person.get("linkedin") or {}).get("url") or ""
            if not name:
                continue
            try:
                contact = self._find(name, domain, profile)
            except ContactError:
                # Keep what is already paid for, such as when the credits run out halfway.
                if found:
                    break
                raise
            if contact:
                contact.designation = (person.get("position") or {}).get("title") or ""
                found.append(contact)
        return found

    def find_email(self, name, domain):
        return self._find(name, domain)

    def _find(self, name, domain, profile=""):
        params = {"fullName": name, "domain": domain}
        if profile:
            params["linkedinUrl"] = profile
        response = self._request("GET", "api/v3/people/email", params=params, missing_ok=True)
        if response is None:
            return None
        data = self._json(response)
        if not data.get("email"):
            return None
        contact = self._checked_now(data["email"], (data.get("quality") or {}).get("status"))
        contact.name, contact.profile_url = name, profile
        return distrust_other_domain(contact, domain)

    def verify(self, email):
        data = self._json(self._request("GET", "v3/verify", params={"email": email}))
        self._check_same(data.get("email"), email)
        temporary = data.get("mailbox_type") == "temporary"
        return self._checked_now(email, "disposable" if temporary else data.get("email_status"))

    def _checked_now(self, email, result):
        status, note = judge(self.label, "accept_all" if result == "catch-all" else result, date.today())
        return FoundContact(email=email.lower(), status=status, note=note)

    def _request(self, method, path, missing_ok=False, **options):
        """The response, or None when nothing was found and `missing_ok` is set."""
        response = self._send(method, URL + path, {"X-Access-Key": self.api_key}, **options)
        if response.status_code == 200:
            return response
        try:
            body = response.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        # A 404 also means a revoked key, which has its own code.
        if missing_ok and response.status_code == 404 and body.get("code") != "KNF":
            return None
        raise self._error(response.status_code, body)

    def _error(self, status, body):
        message = str(body.get("message") or "").lower()
        # The request can contain a person's name or address, so only the status and code are logged.
        logger.warning("Skrapp returned HTTP %s (%s)", status, body.get("code") or body.get("reason"))
        if status == 402 or body.get("email_limit_exeeded") or "credits" in message:  # Skrapp's own spelling.
            return ContactError("Your Skrapp credits are used up for this period.")
        if status == 401 or body.get("code") == "KNF" or (status == 403 and "not authorized" in message):
            return ContactError("Skrapp rejected the API key. Check SKRAPP_API_KEY in .env, then restart the backend.")
        if status in (403, 429):
            return ContactError("Skrapp's request limit was reached. Try again tomorrow.")
        if status in (408, 503):
            return ContactError("Skrapp took too long to respond. Try again.")
        if status == 400:
            return ContactError("Skrapp could not use these details. Check the company website and the name.")
        return ContactError(f"Skrapp returned an error (HTTP {status}). Try again later.")
