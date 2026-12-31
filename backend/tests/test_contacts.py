import json
from datetime import date, timedelta
from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from apps.contacts.models import Contact, ContactSearch
from apps.contacts.services import clean_domain, safe_url
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from integrations.contact_discovery import ContactError, EmailOptOut
from integrations.contact_discovery.hunter import HunterProvider

from .factories import make_job

GET = "integrations.contact_discovery.base.requests.request"
TODAY = date.today().isoformat()
PAGE = [{"uri": "https://example.com/team", "still_on_page": True}]


def reply(data, status=200, error=None):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps({"errors": [{"id": error}]} if error or status != 200 else {"data": data}).encode()
    return response


def person(email, position="Recruiter", status="valid", checked=TODAY, provenance="found", sources=(), **extra):
    return {
        "value": email,
        "first_name": "Asha",
        "last_name": "Example",
        "position": position,
        "provenance": provenance,
        "sources": list(sources),
        "verification": {"date": checked, "status": status},
        **extra,
    }


def found(*emails, domain="example.com"):
    return reply({"domain": domain, "emails": list(emails)})


class HunterTests(SimpleTestCase):
    provider = HunterProvider("secret-key")

    def test_status_rules(self):
        old = (date.today() - timedelta(days=400)).isoformat()
        cases = [
            (person("a@example.com"), "verified"),
            (person("a@example.com", provenance="inferred"), "verified"),  # The mail server confirmed it.
            (person("a@example.com", provenance="inferred", checked=old), "unverified"),
            (person("a@example.com", provenance="inferred", status="accept_all"), "unverified"),
            (person("a@example.com", provenance="inferred", status="unknown", sources=PAGE), "unverified"),
            (person("a@example.com", status="accept_all", sources=PAGE), "public"),
            (person("a@example.com", checked=old, sources=PAGE), "public"),
            (person("a@example.com", status=None, checked=None), "unverified"),
            (person("a@example.com", status="unknown", sources=[{"uri": "https://x.com", "still_on_page": False}]), "unverified"),
            (person("a@example.com", status="invalid", sources=PAGE), "invalid"),
        ]
        for item, expected in cases:
            with patch(GET, return_value=found(item)):
                self.assertEqual(self.provider.search("example.com", "hr")[0].status, expected, item)

    def test_request_keeps_key_out_of_the_address(self):
        with patch(GET, return_value=found(person("a@example.com"))) as get:
            self.provider.search("example.com", "employee")
        self.assertEqual(get.call_args.kwargs["params"]["department"], "it")
        self.assertNotIn("secret-key", str(get.call_args.args) + str(get.call_args.kwargs["params"]))

    def test_shared_hiring_inbox_is_the_fallback(self):
        inboxes = [person(f"{name}@example.com") for name in ("careers", "sales", "accommodations.hr", "privacy")]
        with patch(GET, side_effect=[found(), found(*inboxes)]):
            results = self.provider.search("example.com", "hr")
        self.assertEqual([(c.email, c.name) for c in results], [("careers@example.com", "")])

    def test_refuses_answers_about_another_company_or_address(self):
        with patch(GET, return_value=found(person("a@other.com"), domain="other.com")):
            with self.assertRaisesMessage(ContactError, "other.com"):
                self.provider.search("example.com", "hr")
        with patch(GET, return_value=reply({"email": "b@example.com", "status": "valid"})):
            with self.assertRaises(ContactError):
                self.provider.verify("a@example.com")

    def test_errors(self):
        for status, error, message in [
            (401, "authentication_failed", "rejected the API key"),
            (401, "unauthorized", "plan"),
            (403, None, "Too many"),
            (429, None, "used up"),
            (202, None, "not finished"),
            (500, None, "HTTP 500"),
        ]:
            with patch(GET, return_value=reply(None, status, error)), self.assertRaisesMessage(ContactError, message):
                self.provider.verify("a@example.com")
        with patch(GET, return_value=reply(None, 451)), self.assertRaises(EmailOptOut):
            self.provider.verify("a@example.com")
        with patch(GET, side_effect=requests.Timeout), self.assertRaisesMessage(ContactError, "too long"):
            self.provider.verify("a@example.com")


class CleaningTests(SimpleTestCase):
    def test_domains(self):
        for value, expected in [
            ("https://www.Example.com/careers?x=1", "example.com"),
            ("example.co.in", "example.co.in"),
            ("jobs.lever.co", ""),
            ("https://www.linkedin.com/company/x", ""),
            ("gmail.com", ""),
            ("not a site", ""),
            ("localhost", ""),
            ("127.0.0.1", ""),
            ("http://[bad", ""),
        ]:
            self.assertEqual(clean_domain(value), expected, value)

    def test_links(self):
        self.assertEqual(safe_url("javascript:alert(1)", 500), "")
        self.assertEqual(safe_url("https://example.com/a", 500), "https://example.com/a")


@override_settings(
    LOCAL_SINGLE_USER_MODE=True,
    CONTACT_PROVIDERS={"hunter": {"api_key": "secret-key"}},
    CONTACT_PROVIDER_ORDER=["hunter"],
)
class ContactApiTests(APITestCase):
    def setUp(self):
        self.user = get_local_user()
        self.job = make_job(title="Backend Engineer", application_url="https://careers.example.com/1")
        self.company = self.job.company
        self.url = f"/api/jobs/{self.job.pk}/contacts/"

    def confirm_domain(self):
        self.company.domain = "example.com"
        self.company.save()

    def post(self, url, **body):
        return self.client.post(url, body, format="json")

    def search(self, contact_type, *responses):
        with patch(GET, side_effect=responses):
            return self.post(f"{self.url}search/", contact_type=contact_type)

    def test_website_must_be_confirmed(self):
        panel = self.client.get(self.url).json()
        self.assertEqual((panel["domain"], panel["likely_domain"]), ("", "example.com"))
        with patch(GET) as get:
            self.assertEqual(self.post(f"{self.url}search/", contact_type="hr").status_code, 400)
        get.assert_not_called()
        put = lambda value: self.client.put(f"{self.url}domain/", {"domain": value}, format="json")  # noqa: E731
        self.assertEqual(put("jobs.lever.co").status_code, 400)
        self.assertEqual(put("https://www.example.com/about").json(), {"domain": "example.com"})

    def test_search_stores_and_ranks_both_kinds_separately(self):
        self.confirm_domain()
        hr = found(person("hr@example.com", "HR Manager"), person("rec@example.com", "Technical Recruiter"))
        staff = found(
            person("cto@example.com", "CTO"),
            person("dev@example.com", "Backend Engineer", linkedin="javascript:alert(1)"),
            person("guess@example.com", "Backend Engineer", status="unknown", provenance="inferred"),
        )
        self.assertEqual(self.search("hr", hr).json()["result_count"], 2)
        self.search("employee", staff)
        panel = self.client.get(self.url)
        self.assertNotIn("secret-key", panel.content.decode())
        contacts = panel.json()["contacts"]
        by_type = lambda kind: [c["email"].split("@")[0] for c in contacts if c["contact_type"] == kind]  # noqa: E731
        self.assertEqual(by_type("hr"), ["rec", "hr"])
        self.assertEqual(by_type("employee"), ["dev", "cto", "guess"])
        dev, guess = (next(c for c in contacts if c["email"].startswith(name)) for name in ("dev", "guess"))
        self.assertEqual((dev["profile_url"], dev["can_email"], guess["can_email"]), ("", True, True))

        self.search("employee", found(person("dev@example.com", status="unknown", provenance="inferred")))
        self.assertEqual(Contact.objects.get(email="dev@example.com").verification_status, "verified")
        self.assertEqual(Contact.objects.count(), 5)

    def test_nothing_found_is_remembered_and_failure_is_not(self):
        self.confirm_domain()
        self.assertEqual(self.search("employee", reply(None, 429)).status_code, 502)
        self.assertFalse(ContactSearch.objects.exists())
        self.assertEqual(self.search("employee", found()).json()["result_count"], 0)
        self.assertEqual(len(self.client.get(self.url).json()["searches"]), 1)
        self.assertFalse(Contact.objects.exists())

    def test_manual_contacts(self):
        def add(**values):
            return self.post(self.url, contact_type="employee", name="Ravi Example", **values)

        self.assertEqual(add().status_code, 400)
        self.assertEqual(add(profile_url="ftp://example.com/x").status_code, 400)
        self.assertEqual(add(profile_url="https://example.com/ravi").json()["verification_status"], "not_found")
        self.assertEqual(add(email="Ravi@example.com").json()["verification_status"], "unverified")
        self.assertEqual(add(email="ravi@example.com").status_code, 400)
        self.assertEqual(
            add(email="r2@example.com", source_url="https://example.com/team").json()["verification_status"], "public"
        )

    def test_find_email_then_verify(self):
        self.confirm_domain()
        contact = self.post(self.url, contact_type="hr", name="Asha Example", profile_url="https://example.com/a").json()
        url = f"/api/contacts/{contact['id']}/"
        with patch(GET, return_value=reply({"email": None, "domain": "example.com"})):
            self.assertEqual(self.post(f"{url}find-email/").json()["verification_status"], "not_found")
        guess = {"email": "asha@example.com", "domain": "example.com", "provenance": "inferred",
                 "verification": {"date": TODAY, "status": "accept_all"}}  # fmt: skip
        with patch(GET, return_value=reply(guess)):
            result = self.post(f"{url}find-email/").json()
        self.assertEqual((result["email"], result["can_email"], result["cannot_confirm"]), ("asha@example.com", True, True))

        def verify(status):
            data = {"email": "asha@example.com", "status": status, "verification": {"date": TODAY, "status": status}}
            with patch(GET, return_value=reply(data)):
                return self.post(f"{url}verify/").json()["verification_status"]

        self.assertEqual([verify("valid"), verify("invalid")], ["verified", "invalid"])
        with patch(GET, return_value=reply(None, 451)):
            self.assertEqual(self.post(f"{url}verify/").status_code, 502)
        self.assertFalse(Contact.objects.exists())

    def test_public_contact_stays_public_when_a_check_is_unclear(self):
        contact = self.post(
            self.url, contact_type="hr", email="jobs@example.com", source_url="https://example.com/careers"
        ).json()
        data = {"email": "jobs@example.com", "status": "accept_all", "verification": {"date": TODAY}}
        with patch(GET, return_value=reply(data)):
            result = self.post(f"/api/contacts/{contact['id']}/verify/").json()
        self.assertEqual((result["verification_status"], result["cannot_confirm"]), ("public", False))

    def test_without_a_key(self):
        self.confirm_domain()
        with override_settings(CONTACT_PROVIDERS={"hunter": {"api_key": ""}}), patch(GET) as get:
            self.assertEqual(self.client.get(self.url).json()["providers"], [])
            response = self.post(f"{self.url}search/", contact_type="hr")
        self.assertIn("HUNTER_API_KEY", response.json()["error"]["message"])
        get.assert_not_called()

    def test_other_users_contacts_are_hidden(self):
        contact = self.post(self.url, contact_type="hr", email="a@example.com").json()
        Contact.objects.update(owner=User.objects.create(username="other"))
        self.assertEqual(self.client.get(self.url).json()["contacts"], [])
        url = f"/api/contacts/{contact['id']}/"
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.post(f"{url}verify/").status_code, 404)
        Contact.objects.update(owner=self.user)
        self.assertEqual(self.client.delete(url).status_code, 204)
