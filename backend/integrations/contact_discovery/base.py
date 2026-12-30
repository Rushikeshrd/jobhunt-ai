from dataclasses import dataclass

# The same values as Contact.VerificationStatus.
VERIFIED, PUBLIC, UNVERIFIED, INVALID = "verified", "public", "unverified", "invalid"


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

    def __init__(self, api_key):
        self.api_key = api_key

    def suggest_domains(self, company):
        """Return [{"name", "domain"}] for a company name, most likely first."""
        raise NotImplementedError

    def search(self, domain, contact_type):
        """Return FoundContact objects for "hr" or "employee"."""
        raise NotImplementedError

    def find_email(self, name, domain):
        """Return a FoundContact, or None when no email is known."""
        raise NotImplementedError

    def verify(self, email):
        """Return a FoundContact with the current status of one address."""
        raise NotImplementedError
