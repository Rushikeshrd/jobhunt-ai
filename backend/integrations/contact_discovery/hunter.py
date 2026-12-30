"""Hunter.io. https://hunter.io/api-documentation/v2

A search uses 1 credit and a verification 0.5. Repeating a search in the same billing period is free.
"""

import logging
import re
from datetime import date, timedelta

import requests

from .base import INVALID, PUBLIC, UNVERIFIED, VERIFIED, ContactError, ContactProvider, EmailOptOut, FoundContact

logger = logging.getLogger(__name__)

URL = "https://api.hunter.io/v2/"
TIMEOUT = (5, 30)
LIMIT = 10  # The free plan's maximum, and what one credit covers.
MAX_VERIFICATION_AGE = timedelta(days=180)  # People leave; an old check says little.
DEPARTMENTS = {"hr": "hr", "employee": "it"}  # Hunter files software engineers under "it".
_HIRING_INBOX = re.compile(r"(career|job|recruit|talent|hiring|^hr$|^hr[._-])", re.I)
_NOT_FOR_HIRING = re.compile(r"accommodat|accessib", re.I)


class HunterProvider(ContactProvider):
    key = "hunter"
    label = "Hunter"

    def suggest_domains(self, company):
        items = self._get("domains-suggestion", query=company[:100], limit=5)
        if not isinstance(items, list):
            raise ContactError("Hunter returned an unexpected answer. Try again.")
        return [{"name": item.get("name") or "", "domain": item["domain"]} for item in items if item.get("domain")]

    def search(self, domain, contact_type):
        found = self._search(domain, type="personal", department=DEPARTMENTS[contact_type])
        if not found and contact_type == "hr":
            # Smaller companies often publish only a shared hiring address.
            found = [
                contact
                for contact in self._search(domain, type="generic")
                if _HIRING_INBOX.search(local := contact.email.split("@")[0]) and not _NOT_FOR_HIRING.search(local)
            ]
            for contact in found:
                contact.name, contact.designation = "", "Shared hiring inbox"
        return found

    def _search(self, domain, **filters):
        data = self._get("domain-search", domain=domain, limit=LIMIT, **filters)
        if not data.get("domain"):
            return []
        self._check_same(data["domain"], domain)
        contacts = []
        for item in data.get("emails") or []:
            if item.get("value"):
                contacts.append(self._contact(item, item["value"], item.get("linkedin")))
        return contacts

    def find_email(self, name, domain):
        data = self._get("email-finder", domain=domain, full_name=name)
        if not data.get("email"):
            return None
        self._check_same(data.get("domain"), domain)
        return self._contact(data, data["email"], data.get("linkedin_url"))

    def verify(self, email):
        data = self._get("email-verifier", email=email)
        self._check_same((data.get("email") or "").lower(), email.lower())
        # The verifier reports the status itself, not inside "verification".
        verification = {**(data.get("verification") or {}), "status": data.get("status")}
        return self._contact(data | {"verification": verification}, email, None)

    def _contact(self, item, email, profile_url):
        source = next(
            (s.get("uri") for s in item.get("sources") or [] if s.get("still_on_page") is not False and s.get("uri")), ""
        )
        status, note = _status(item.get("verification") or {}, item.get("provenance"), source)
        return FoundContact(
            email=email.lower(),
            status=status,
            note=note,
            name=" ".join(filter(None, [item.get("first_name"), item.get("last_name")])),
            designation=item.get("position") or "",
            profile_url=profile_url or "",
            source_url=source,
        )

    def _check_same(self, received, requested):
        if received != requested:
            raise ContactError(f"Hunter answered for {received or 'nothing'} instead of {requested}, so nothing was saved.")

    def _get(self, path, **params):
        try:
            response = requests.get(
                URL + path,
                params=params,
                headers={"X-API-KEY": self.api_key, "User-Agent": "contact-lookup/1.0"},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            raise ContactError("Hunter took too long to respond. Try again.") from exc
        except requests.RequestException as exc:
            raise ContactError("Could not connect to Hunter.") from exc
        if response.status_code != 200:
            raise self._error(response)
        try:
            data = response.json()["data"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ContactError("Hunter returned an unexpected answer. Try again.") from exc
        if not isinstance(data, dict | list):
            raise ContactError("Hunter returned an unexpected answer. Try again.")
        return data

    def _error(self, response):
        try:
            code = response.json()["errors"][0].get("id")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            code = None
        # The request can contain a person's name or address, so only the status and code are logged.
        logger.warning("Hunter returned HTTP %s (%s)", response.status_code, code)
        status = response.status_code
        if status == 401 and code == "unauthorized":
            return ContactError("Your Hunter plan does not include this lookup.")
        if status == 401:
            return ContactError("Hunter rejected the API key. Check HUNTER_API_KEY in .env, then restart the backend.")
        if status == 403:
            return ContactError("Too many requests to Hunter. Wait a minute and try again.")
        if status == 429:
            return ContactError("Your Hunter credits are used up for this period.")
        if status == 451:
            return EmailOptOut("This person asked Hunter not to process their data.")
        if status in (202, 222):
            return ContactError("Hunter has not finished checking this address. Try again in a minute.")
        if status == 400:
            return ContactError("Hunter could not use these details. Check the company website and the name.")
        return ContactError(f"Hunter returned an error (HTTP {status}). Try again later.")


def _status(verification, provenance, source):
    """Decide how far an address can be trusted. A guessed address is never verified by its pattern alone."""
    status = verification.get("status")
    if status == "invalid":
        return INVALID, "Hunter reports that this address does not accept mail."
    if status == "disposable":
        return INVALID, "This is a disposable address."
    checked = _date(verification.get("date"))
    if status == "valid" and checked and date.today() - checked <= MAX_VERIFICATION_AGE:
        return VERIFIED, f"The mail server confirmed this address on {checked:%d %b %Y}."

    if status == "valid":
        doubt = f"Last confirmed on {checked:%d %b %Y}, which is too long ago." if checked else "The date of the last check is unknown."
    elif status == "accept_all":
        doubt = "The company's mail server accepts every address, so this one cannot be confirmed."
    else:
        doubt = "Delivery is not confirmed."
    if source and provenance != "inferred":
        return PUBLIC, f"Published on a web page. {doubt}"
    if provenance == "inferred":
        return UNVERIFIED, f"Guessed from the company's email pattern. {doubt}"
    return UNVERIFIED, doubt


def _date(value):
    try:
        return date.fromisoformat(value or "")
    except (ValueError, TypeError):
        return None
