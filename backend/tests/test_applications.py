from datetime import date, timedelta

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application, StatusChange
from apps.contacts.models import Contact
from apps.outreach.models import OutreachEmail
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from apps.resumes.models import TailoredResumeVersion

from .factories import make_job, make_resume


@override_settings(LOCAL_SINGLE_USER_MODE=True)
class ApplicationTests(APITestCase):
    def setUp(self):
        self.user = get_local_user()
        self.job = make_job()

    def set_status(self, status):
        return self.client.put(f"/api/jobs/{self.job.pk}/application/", {"status": status}, format="json").json()

    def track(self, status="saved"):
        self.url = f"/api/applications/{self.set_status(status)['application_id']}/"
        return self.client.get(self.url).json()

    def patch(self, **values):
        return self.client.patch(self.url, values, format="json")

    def make_contact(self, company):
        return Contact.objects.create(
            owner=self.user, company=company, name="Ravi Sample", contact_type="hr", discovered_at=timezone.now()
        )

    def make_version(self, number=1, **values):
        return TailoredResumeVersion.objects.create(
            owner=self.user, job=self.job, version_number=number, content={}, source_snapshot={}, **({"status": "final"} | values)
        )

    def test_history_records_each_change_once(self):
        self.track()
        self.set_status("saved")
        self.set_status("applied")
        self.patch(status="interview")
        self.patch(status="interview", notes="Call on Monday")
        OutreachEmail.objects.create(
            owner=self.user, job=self.job, kind="hr", recipient_email="a@example.com", subject="Hello", body="x",
            status="sent", approved_at=timezone.now(), sent_at=timezone.now(),
        )  # fmt: skip
        OutreachEmail.objects.create(owner=self.user, job=self.job, kind="hr", recipient_email="b@example.com", subject="Draft", body="x")
        detail = self.client.get(self.url).json()
        self.assertEqual([e.get("status", e.get("subject")) for e in detail["history"]], ["Hello", "interview", "applied", "saved"])
        self.assertEqual(detail["notes"], "Call on Monday")
        self.assertEqual(Application.objects.count(), 1)

    def test_applied_date(self):
        self.assertIsNone(self.track()["applied_at"])
        self.assertIsNotNone(self.patch(status="applied").json()["applied_at"])
        day = date.today() - timedelta(days=3)
        self.assertTrue(self.patch(applied_on=day.isoformat()).json()["applied_at"].startswith(day.isoformat()))
        self.assertTrue(self.patch(status="rejected").json()["applied_at"].startswith(day.isoformat()))
        self.assertEqual(self.patch(applied_on=(date.today() + timedelta(days=5)).isoformat()).status_code, 400)
        self.assertIsNone(self.patch(status="saved").json()["applied_at"])

    def test_resume_and_contact_must_fit_the_job(self):
        self.track()
        resume, version = make_resume(self.user), self.make_version()
        contact = self.make_contact(self.job.company)
        detail = self.client.get(self.url).json()
        self.assertEqual((len(detail["resume_options"]), len(detail["contact_options"])), (2, 1))
        saved = self.patch(resume={"type": "tailored", "id": str(version.pk)}, contact=str(contact.pk)).json()
        self.assertEqual((saved["resume"]["label"], saved["contact"]["name"]), ("Tailored, version 1", "Ravi Sample"))
        self.assertEqual(self.patch(resume={"type": "original", "id": str(resume.pk)}).json()["resume"]["type"], "original")

        other = make_job()
        foreign = self.make_version(status="draft", number=2)
        self.assertEqual(self.patch(contact=str(self.make_contact(other.company).pk)).status_code, 400)
        self.assertEqual(self.patch(resume={"type": "tailored", "id": str(foreign.pk)}).status_code, 400)
        # A refused update changes nothing, including the other values sent with it.
        self.assertEqual(self.patch(status="offered", contact=str(foreign.pk)).status_code, 400)
        self.assertEqual(self.client.get(self.url).json()["status"], "saved")
        self.assertIsNone(self.patch(resume=None, contact=None).json()["resume"])

    def test_stop_tracking_keeps_sent_emails(self):
        self.track("applied")
        OutreachEmail.objects.create(
            owner=self.user, job=self.job, application=Application.objects.get(), kind="hr", recipient_email="a@example.com",
            subject="Hello", body="x", status="sent", approved_at=timezone.now(), sent_at=timezone.now(),
        )  # fmt: skip
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertEqual((StatusChange.objects.count(), OutreachEmail.objects.count()), (0, 1))
        self.assertIsNone(self.client.get(f"/api/jobs/{self.job.pk}/").json()["application_status"])

    def test_other_users_applications_are_hidden(self):
        self.track()
        self.assertEqual(len(self.client.get("/api/applications/").json()), 1)
        Application.objects.update(owner=User.objects.create(username="other"))
        self.assertEqual(self.client.get("/api/applications/").json(), [])
        for response in (self.client.get(self.url), self.patch(notes="x"), self.client.delete(self.url)):
            self.assertEqual(response.status_code, 404)
