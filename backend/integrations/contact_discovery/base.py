import logging
import re
from dataclasses import dataclass
from datetime import date, timedelta

import requests

logger = logging.getLogger(__name__)

# The same values as Contact.VerificationStatus.
VERIFIED, PUBLIC, UNVERIFIED, INVALID = "verified", "public", "unverified", "invalid"

TIMEOUT = (5, 30)
MAX_VERIFICATION_AGE = timedelta(days=180)  # People leave; an old check says little.

_HIRING_INBOX = re.compile(r"(career|job|recruit|talent|hiring|^hr$|^hr[._-])", re.I)
_NOT_FOR_HIRING = re.compile(r"accommodat|accessib", re.I)

# Job titles for providers that search by title instead of department.
JOB_TITLES = {
    "hr": ["recruiter", "talent acquisition", "human resources", "hiring manager"],
    "employee": ["software engineer", "software developer", "backend engineer", "frontend engineer", "full stack"],
}


class ContactError(Exception):
    """The provider could not answer. The message is safe to show to the user."""


class EmailOptOut(ContactError):
    """The person asked for their data not to be processed, so it must not be kept."""


@dataclass
class FoundContact:
    """A person or shared inbox in the common format. Unknown values stay empty."""

    email: str
    status: str
    note: str = ""
    name: str = ""
    designation: str = ""
    profile_url: str = ""
    source_url: str = ""


class ContactProvider:
    """To add a provider: subclass this, then list it in PROVIDERS and in settings."""

    key = ""
    label = ""
    can_verify = True  # Whether verify() is available.

    def __init__(self, api_key):
        self.api_key = api_key

    def suggest_domains(self, company):
        """Return [{"name", "domain"}] for a company name, most likely first. Optional."""
        return []

    def search(self, domain, contact_type):
        """Return FoundContact objects for "hr" or "employee"."""
        raise NotImplementedError

    def find_email(self, name, domain):
        """Return a FoundContact, or None when no email is known."""
        raise NotImplementedError

    def verify(self, email):
        """Return a FoundContact with the current status of one address."""
        raise NotImplementedError

    def _send(self, method, url, headers, **options):
        """Make one request. Raises ContactError only when there is no response at all."""
        try:
            return requests.request(
                method,
                url,
                headers={"User-Agent": "contact-lookup/1.0", **headers},
                timeout=TIMEOUT,
                allow_redirects=False,
                **options,
            )
        except requests.Timeout as exc:
            raise ContactError(f"{self.label} took too long to respond. Try again.") from exc
        except requests.RequestException as exc:
            raise ContactError(f"Could not connect to {self.label}.") from exc

    def _json(self, response):
        """The body as a dict. Anything else is an unexpected answer."""
        try:
            body = response.json()
        except ValueError as exc:
            raise self._unexpected() from exc
        if not isinstance(body, dict):
            raise self._unexpected()
        return body

    def _unexpected(self):
        return ContactError(f"{self.label} returned an unexpected answer. Try again.")

    def _check_same(self, received, requested):
        if (received or "").lower() != requested.lower():
            raise ContactError(
                f"{self.label} answered for {received or 'nothing'} instead of {requested}, so nothing was saved."
            )


def is_hiring_inbox(email):
    local = email.split("@")[0]
    return bool(_HIRING_INBOX.search(local)) and not _NOT_FOR_HIRING.search(local)


ACCEPTS_ALL = "The company's mail server accepts every address, so this one cannot be confirmed."


def judge(label, status, checked=None, source="", inferred=False):
    """Decide how far an address can be trusted. A guessed address is never verified by its pattern alone.

    `status` is valid, invalid, disposable, accept_all or anything else for unknown. `checked` is the
    date of that check, and `source` a page that publishes the address.
    """
    if status == "invalid":
        return INVALID, f"{label} reports that this address does not accept mail."
    if status == "disposable":
        return INVALID, "This is a disposable address."
    if status == "valid" and checked and date.today() - checked <= MAX_VERIFICATION_AGE:
        return VERIFIED, f"The mail server confirmed this address on {checked:%d %b %Y}."

    if status == "valid":
        doubt = f"Last confirmed on {checked:%d %b %Y}, which is too long ago." if checked else "The date of the last check is unknown."
    elif status == "accept_all":
        doubt = ACCEPTS_ALL
    else:
        doubt = "Delivery is not confirmed."
    if source and not inferred:
        return PUBLIC, f"Published on a web page. {doubt}"
    if inferred:
        return UNVERIFIED, f"Guessed from the company's email pattern. {doubt}"
    return UNVERIFIED, doubt


def distrust_other_domain(contact, domain):
    """An address outside the confirmed website may belong to a former or different employer."""
    host = contact.email.rsplit("@", 1)[-1]
    if contact.status != INVALID and host != domain and not host.endswith(f".{domain}"):
        contact.status = UNVERIFIED
        contact.note = f"This address is at {host}, not {domain}. Check that the person still works there."
    return contact


def parse_date(value):
    """The day from an ISO date or timestamp, or None."""
    try:
        return date.fromisoformat((value or "")[:10])
    except (ValueError, TypeError):
        return None
