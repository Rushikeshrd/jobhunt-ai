from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.contacts.models import Contact
from apps.jobs.models import Company
from apps.outreach.models import OutreachEmail
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from integrations.contact_discovery import FoundContact, get_providers

from .factories import make_job

URL = "/api/contacts/"


@override_settings(LOCAL_SINGLE_USER_MODE=True)
class ContactDirectoryTests(APITestCase):
    def setUp(self):
        self.user = get_local_user()

    def add(self, company, email, **values):
        body = {"company": company, "contact_type": "hr", "name": "Asha Example", "email": email, **values}
        return self.client.post(URL, body, format="json")

    def companies(self):
        return self.client.get(URL).json()["companies"]

    def test_added_contact_appears_on_the_companys_jobs(self):
        job = make_job(company=Company.objects.create(name="Acme", normalized_name="acme"))
        # The same employer written differently is not created twice.
        self.assertEqual(self.add("Acme Pvt. Ltd.", "hr@acme.com").status_code, 201)
        self.assertEqual(Company.objects.filter(name__startswith="Acme").count(), 1)
        on_job = self.client.get(f"/api/jobs/{job.pk}/contacts/").json()["contacts"]
        self.assertEqual([c["email"] for c in on_job], ["hr@acme.com"])
        self.assertEqual(self.client.get(f"/api/jobs/{job.pk}/").json()["contact_count"], 1)
        self.assertEqual(self.client.get("/api/jobs/").json()["results"][0]["contact_count"], 1)

    def test_new_company_and_rejected_contacts(self):
        self.assertEqual(self.add("Zeta", "hr@zeta.com").status_code, 201)
        self.assertEqual((self.companies()[0]["name"], self.companies()[0]["jobs"]), ("Zeta", []))
        self.assertEqual(self.add("Zeta", "HR@zeta.com").status_code, 400)
        self.assertEqual(self.add("", "x@zeta.com").status_code, 400)
        self.assertEqual(self.add("Nobody", "", name="").status_code, 400)
        self.assertEqual(list(Company.objects.values_list("name", flat=True)), ["Zeta"])

    def test_groups_by_company_with_usable_jobs_and_last_email(self):
        acme = Company.objects.create(name="Acme", normalized_name="acme")
        make_job(company=acme, title="Open")
        tracked = make_job(company=acme, title="Tracked", is_active=False)
        make_job(company=acme, title="Closed", is_active=False)
        make_job()  # A company without contacts is not listed.
        Application.objects.create(owner=self.user, job=tracked, status="saved")
        self.add("beta", "b@beta.com")
        self.add("Acme", "a@acme.com")
        self.add("Acme", "z@acme.com", contact_type="employee", name="Zoya Example")
        now = timezone.now()
        contact = Contact.objects.get(email="a@acme.com")
        common = {"owner": self.user, "job": tracked, "contact": contact, "kind": "hr", "recipient_email": contact.email}
        OutreachEmail.objects.create(**common, status="sent", approved_at=now, sent_at=now)
        OutreachEmail.objects.create(**common, status="draft")

        first, second = self.companies()
        self.assertEqual((first["name"], second["name"]), ("Acme", "beta"))
        self.assertEqual([job["title"] for job in first["jobs"]], ["Tracked", "Open"])
        emailed = {c["email"]: bool(c["last_emailed_at"]) for c in first["contacts"]}
        self.assertEqual(emailed, {"a@acme.com": True, "z@acme.com": False})

    @override_settings(CONTACT_PROVIDERS={"hunter": {"api_key": "h"}}, CONTACT_PROVIDER_ORDER=["hunter"])
    def test_bounced_address_stays_blocked_until_undone(self):
        job = make_job()
        job.company.domain = "acme.com"
        job.company.save()
        url = f"{URL}{self.add(job.company.name, 'a@acme.com').json()['id']}/"
        bounced = self.client.post(f"{url}bounced/").json()
        self.assertEqual((bounced["verification_status"], bounced["can_email"]), ("invalid", False))
        self.assertEqual(self.client.post(f"{url}verify/").status_code, 400)

        # A provider that still calls it verified does not unblock it.
        found = [FoundContact(email="a@acme.com", status="verified")]
        with patch.object(type(get_providers()[0]), "search", return_value=found):
            self.client.post(f"/api/jobs/{job.pk}/contacts/search/", {"contact_type": "hr"}, format="json")
        contact = self.companies()[0]["contacts"][0]
        self.assertEqual((contact["can_email"], bool(contact["bounced_at"])), (False, True))
        draft = self.client.post("/api/outreach/", {"job": str(job.pk), "contact": contact["id"]}, format="json")
        self.assertEqual(draft.status_code, 400)

        restored = self.client.delete(f"{url}bounced/").json()
        self.assertEqual((restored["verification_status"], restored["can_email"]), ("unverified", True))

    def test_other_users_contacts_are_hidden(self):
        job = make_job()
        self.add(job.company.name, "a@example.com")
        Contact.objects.update(owner=User.objects.create(username="other"))
        self.assertEqual(self.companies(), [])
        self.assertEqual(self.client.get(f"/api/jobs/{job.pk}/").json()["contact_count"], 0)
