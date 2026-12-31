"""Apollo. https://docs.apollo.io

Searching is free but hides emails. Each person is then unlocked for 1 credit, so a search unlocks only a few.
Apollo showed these endpoints as not included in a Free plan account on 2026-12-31. Its docs mention only a work email.
"""

import logging

from .base import (
    JOB_TITLES,
    UNVERIFIED,
    ContactError,
    ContactProvider,
    FoundContact,
    distrust_other_domain,
    judge,
)

logger = logging.getLogger(__name__)

URL = "https://api.apollo.io/api/v1/"
MAX_PEOPLE = 5  # Each one costs a credit. Apollo accepts at most 10 in one request.
_NO_EMAIL = "email_not_unlocked"


class ApolloProvider(ContactProvider):
    key = "apollo"
    label = "Apollo"
    can_verify = False  # Its email checker is a beta feature that answers later, not in the same request.

    def search(self, domain, contact_type):
        people = self._post(
            "mixed_people/api_search",
            params={
                "q_organization_domains_list[]": [domain],
                "person_titles[]": JOB_TITLES[contact_type],
                "contact_email_status[]": ["verified"],
                "per_page": MAX_PEOPLE,
            },
        ).get("people")
        if not isinstance(people, list):
            raise self._unexpected()
        ids = [person["id"] for person in people[:MAX_PEOPLE] if person.get("id")]
        if not ids:
            return []
        matches = self._post("people/bulk_match", json={"details": [{"id": person_id} for person_id in ids]}).get("matches")
        if not isinstance(matches, list):
            raise self._unexpected()
        # People who could not be matched come back as null.
        return [contact for person in matches if person and (contact := self._contact(person, domain))]

    def find_email(self, name, domain):
        person = self._post("people/match", params={"name": name, "domain": domain}).get("person")
        # A weak match may be somebody else with a similar name.
        if not person or person.get("match_confidence") in ("none", "low"):
            return None
        return self._contact(person, domain)

    def _contact(self, person, domain):
        email = (person.get("email") or "").lower()
        if not email or email.startswith(_NO_EMAIL):
            return None
        if person.get("email_status") == "verified":
            status = UNVERIFIED
            note = "Apollo lists this address as verified, but not when it was checked."
        else:
            status, note = judge(self.label, "unknown")
        contact = FoundContact(
            email=email,
            status=status,
            note=note,
            name=person.get("name") or "",
            designation=person.get("title") or "",
            profile_url=person.get("linkedin_url") or "",
        )
        # Apollo's domain filter also matches previous employers.
        return distrust_other_domain(contact, domain)

    def _post(self, path, **options):
        response = self._send("POST", URL + path, {"X-Api-Key": self.api_key, "Cache-Control": "no-cache"}, **options)
        if response.status_code != 200:
            raise self._error(response)
        return self._json(response)

    def _error(self, response):
        try:
            body = response.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        details = body.get("error_details") if isinstance(body.get("error_details"), dict) else {}
        code = details.get("code") or body.get("error_code")
        message = f"{details.get('message') or ''} {body.get('error') or ''}".lower()
        # The request can contain a person's name, so only the status and code are logged.
        logger.warning("Apollo returned HTTP %s (%s)", response.status_code, code)
        status = response.status_code
        if status == 402 or "credit" in message:
            return ContactError("Your Apollo credits are used up for this period.")
        if status == 401:
            return ContactError("Apollo rejected the API key. Check APOLLO_API_KEY in .env, then restart the backend.")
        if status == 403:
            return ContactError(
                "Apollo did not allow this lookup. It may need a paid plan, or a key with access to people search and "
                "enrichment."
            )
        if status == 429:
            return ContactError("Apollo's request limit was reached. Try again later.")
        if status in (400, 422):
            return ContactError("Apollo could not use these details. Check the company website and the name.")
        return ContactError(f"Apollo returned an error (HTTP {status}). Try again later.")
