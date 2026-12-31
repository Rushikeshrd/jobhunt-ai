"""Apollo and Skrapp, and moving from one provider to the next. Replies follow each provider's documentation."""

import json
from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from apps.contacts.models import Contact, ContactSearch
from integrations.contact_discovery import ContactError, get_providers
from integrations.contact_discovery.apollo import ApolloProvider
from integrations.contact_discovery.skrapp import SkrappProvider

from .factories import make_job

SEND = "integrations.contact_discovery.base.requests.request"


def reply(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(body).encode()
    return response


def sending(*responses):
    return patch(SEND, side_effect=list(responses))


def apollo_person(email="asha@example.com", **extra):
    return {"name": "Asha Example", "title": "Recruiter", "email": email, "email_status": "verified",
            "linkedin_url": "http://www.linkedin.com/in/asha", "match_confidence": "high", **extra}  # fmt: skip


def apollo_error(status, code="", message=""):
    return reply({"error_details": {"code": code, "message": message}}, status)


APOLLO_PEOPLE = reply({"people": [{"id": str(n), "first_name": "Asha"} for n in range(9)]})
APOLLO_NOBODY = reply({"people": []})


class ApolloTests(SimpleTestCase):
    provider = ApolloProvider("the-key")

    def test_search_unlocks_a_few_people(self):
        matches = [
            apollo_person(), None, apollo_person("asha@former.com"), apollo_person("email_not_unlocked@domain.com"),
            apollo_person(None),
        ]  # fmt: skip
        with sending(APOLLO_PEOPLE, reply({"matches": matches})) as send:
            found = self.provider.search("example.com", "hr")
        # Apollo gives no date for its check, so nothing is trusted yet.
        self.assertEqual([(c.email, c.status) for c in found],
                         [("asha@example.com", "unverified"), ("asha@former.com", "unverified")])  # fmt: skip
        self.assertIn("not when it was checked", found[0].note)
        self.assertIn("former.com", found[1].note)
        search, unlock = send.call_args_list
        self.assertEqual(search.kwargs["params"]["q_organization_domains_list[]"], ["example.com"])
        self.assertEqual(len(unlock.kwargs["json"]["details"]), 5)
        self.assertNotIn("the-key", str(search.args) + str(search.kwargs["params"]))

    def test_nobody_found_unlocks_nothing(self):
        with sending(APOLLO_NOBODY) as send:
            self.assertEqual(self.provider.search("example.com", "hr"), [])
        self.assertEqual(send.call_count, 1)

    def test_find_email_ignores_weak_matches(self):
        for person, expected in [
            (apollo_person(), "asha@example.com"),
            (apollo_person(match_confidence="low"), None),
            (apollo_person(None), None),
            (None, None),
        ]:
            with sending(reply({"person": person})):
                found = self.provider.find_email("Asha Example", "example.com")
            self.assertEqual(found and found.email, expected)

    def test_errors(self):
        for response, message in [
            (apollo_error(401, "AUTH.AUTHENTICATION.API_KEY_INVALID"), "rejected the API key"),
            (apollo_error(403, "AUTH.AUTHORIZATION.ENDPOINT_ACCESS_DENIED"), "paid plan"),
            (reply({"error": "You have insufficient credits"}, 422), "used up"),
            (apollo_error(429, "USAGE.RATE_LIMIT.API_RATE_LIMIT_EXCEEDED"), "request limit"),
            (reply({"error": "Invalid parameters"}, 422), "could not use"),
            (reply([], 500), "HTTP 500"),
        ]:
            with sending(response), self.assertRaisesMessage(ContactError, message):
                self.provider.search("example.com", "hr")


class SkrappTests(SimpleTestCase):
    provider = SkrappProvider("the-key")
    people = {
        "results": [
            {"name": {"full": f"Person {n}"}, "linkedin": {"url": f"https://www.linkedin.com/in/{n}"},
             "position": {"title": "Recruiter"}}
            for n in range(5)
        ]
    }  # fmt: skip
    missing = {"status": "404", "message": "Not found"}
    no_credits = {"status": 403, "email_limit_exeeded": True, "message": "Not authorized"}

    def email(self, address, status="valid"):
        return reply({"email": address, "quality": {"status": status}})

    def test_search_looks_up_a_few_people(self):
        answers = [self.email("p0@example.com"), reply(self.missing, 404), self.email("p2@example.com", "catch-all")]
        with sending(reply(self.people), *answers) as send:
            found = self.provider.search("example.com", "employee")
        self.assertEqual([(c.email, c.name, c.status) for c in found],
                         [("p0@example.com", "Person 0", "verified"), ("p2@example.com", "Person 2", "unverified")])  # fmt: skip
        self.assertEqual(found[0].designation, "Recruiter")
        self.assertEqual(send.call_count, 4)

    def test_running_out_halfway_keeps_what_was_found(self):
        with sending(reply(self.people), self.email("p0@example.com"), reply(self.no_credits, 403)):
            self.assertEqual(len(self.provider.search("example.com", "hr")), 1)
        with sending(reply(self.people), reply(self.no_credits, 403)), self.assertRaisesMessage(ContactError, "used up"):
            self.provider.search("example.com", "hr")

    def test_verify_and_errors(self):
        body = {"email": "a@example.com", "email_status": "valid", "mailbox_type": "professional"}
        with sending(reply(body)):
            self.assertEqual(self.provider.verify("a@example.com").status, "verified")
        with sending(reply(body | {"mailbox_type": "temporary"})):
            self.assertEqual(self.provider.verify("a@example.com").status, "invalid")
        for status, body, message in [
            (403, {"message": "Not enough credits"}, "used up"),
            (403, {"message": "Not authorized"}, "rejected the API key"),
            (404, {"code": "KNF"}, "rejected the API key"),
            (403, {"message": "Forbidden."}, "request limit"),
            (500, {}, "HTTP 500"),
        ]:
            with sending(reply(body, status)), self.assertRaisesMessage(ContactError, message):
                self.provider.find_email("Asha Example", "example.com")


KEYS = {"hunter": {"api_key": "h"}, "apollo": {"api_key": "a"}, "skrapp": {"api_key": "s"}}
HUNTER_EMPTY = {"data": {"domain": "example.com", "emails": []}}
SKRAPP_NOBODY = {"results": []}


@override_settings(LOCAL_SINGLE_USER_MODE=True, CONTACT_PROVIDERS=KEYS, CONTACT_PROVIDER_ORDER=["hunter", "apollo", "skrapp"])
class FallbackTests(APITestCase):
    def setUp(self):
        self.job = make_job()
        self.job.company.domain = "example.com"
        self.job.company.save()
        self.url = f"/api/jobs/{self.job.pk}/contacts/"

    def search(self, *responses, **body):
        with sending(*responses) as send:
            response = self.client.post(f"{self.url}search/", {"contact_type": "employee", **body}, format="json")
        return response, send.call_count

    def add(self, **values):
        body = {"contact_type": "hr", "name": "Asha Example", **values}
        return self.client.post(self.url, body, format="json").json()["id"]

    def test_only_providers_with_keys_in_the_chosen_order(self):
        self.assertEqual([p.key for p in get_providers()], ["hunter", "apollo", "skrapp"])
        with override_settings(CONTACT_PROVIDER_ORDER=["skrapp", "typo", "hunter"]):
            self.assertEqual([p.key for p in get_providers()], ["skrapp", "hunter"])
        with override_settings(CONTACT_PROVIDERS=KEYS | {"apollo": {"api_key": ""}}):
            self.assertEqual([p.key for p in get_providers()], ["hunter", "skrapp"])

    def test_moves_on_when_credits_run_out(self):
        response, calls = self.search(reply({}, 429), APOLLO_PEOPLE, reply({"matches": [apollo_person()]}))
        body = response.json()
        self.assertEqual((body["result_count"], body["providers"], calls), (1, ["Apollo"], 3))
        self.assertIn("Hunter credits are used up", body["problems"][0])
        contact = self.client.get(self.url).json()["contacts"][0]
        self.assertEqual((contact["provider"], contact["provider_label"]), ("apollo", "Apollo"))

    def test_moves_on_when_nobody_is_found(self):
        response, calls = self.search(reply(HUNTER_EMPTY), APOLLO_NOBODY, reply(SKRAPP_NOBODY))
        body = response.json()
        self.assertEqual((body["result_count"], body["providers"]), (0, ["Hunter", "Apollo", "Skrapp"]))
        self.assertEqual((calls, body["problems"]), (3, []))

    def test_first_success_spends_nothing_elsewhere(self):
        found = {"data": {"domain": "example.com", "emails": [{"value": "a@example.com"}]}}
        self.assertEqual(self.search(reply(found))[1], 1)

    def test_all_failing_is_an_error_and_not_remembered(self):
        response, _ = self.search(reply({}, 429), apollo_error(403), reply({"message": "Not enough credits"}, 403))
        self.assertEqual(response.status_code, 502)
        for name in ("Hunter", "Apollo", "Skrapp"):
            self.assertIn(name, response.json()["error"]["message"])
        self.assertFalse(ContactSearch.objects.exists())

    def test_one_chosen_provider(self):
        response, calls = self.search(APOLLO_NOBODY, provider="apollo")
        self.assertEqual((response.json()["providers"], calls), (["Apollo"], 1))
        with override_settings(CONTACT_PROVIDERS=KEYS | {"skrapp": {"api_key": ""}}):
            self.assertEqual(self.search(provider="skrapp")[0].status_code, 400)

    def test_opt_out_is_not_worked_around(self):
        contact = self.add(email="a@example.com")
        with sending(reply({}, 451)) as send:
            response = self.client.post(f"/api/contacts/{contact}/verify/")
        self.assertEqual((response.status_code, send.call_count), (502, 1))
        self.assertFalse(Contact.objects.exists())

    def test_verifying_skips_providers_that_cannot(self):
        url = f"/api/contacts/{self.add(email='a@example.com')}/verify/"
        with override_settings(CONTACT_PROVIDER_ORDER=["apollo"]), sending() as send:
            self.assertIn("can check addresses", self.client.post(url).json()["error"]["message"])
        send.assert_not_called()
        with sending(reply({}, 429), reply({"email": "a@example.com", "email_status": "valid"})):
            self.assertEqual(self.client.post(url).json()["verification_status"], "verified")

    def test_find_email_falls_back(self):
        contact = self.add(profile_url="https://example.com/a")
        with sending(reply({"data": {"email": None}}), reply({"person": apollo_person()})):
            found = self.client.post(f"/api/contacts/{contact}/find-email/").json()
        self.assertEqual((found["email"], found["can_email"]), ("asha@example.com", True))
