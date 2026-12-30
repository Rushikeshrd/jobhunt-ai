import base64
import json
import shutil
import tempfile
from datetime import timedelta
from email import message_from_bytes
from email.policy import default
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.contacts.models import Contact
from apps.matching.services import refresh_matches
from apps.outreach.models import GmailAccount, OutreachEmail
from apps.outreach.services import UNKNOWN
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from integrations.ai.groq import GroqProvider
from integrations.gmail import DeliveryUnknown, GmailAuthError, GmailClient, GmailError
from integrations.gmail.client import SEND_SCOPE, SEND_URL, TOKEN_URL

from .factories import make_job, make_resume
from .test_tailoring import SOURCE

POST = "integrations.gmail.client.requests.post"
GOOGLE = {"client_id": "client", "client_secret": "top-secret", "redirect_uri": "http://127.0.0.1:5173/api/gmail/callback/"}


def reply(data, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(data).encode()
    return response


def id_token(email):
    return "x." + base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).rstrip(b"=").decode() + ".y"


class FakeGoogle:
    """Answers like Google's servers and records the emails it receives."""

    def __init__(self):
        self.sent, self.token, self.send_result = [], None, None

    def __call__(self, url, data=None, **kwargs):
        if url == TOKEN_URL:
            if self.token is not None:  # An error response is falsy.
                return self.token
            return reply(
                {"access_token": "access", "refresh_token": "refresh-me", "scope": f"openid {SEND_SCOPE}",
                 "id_token": id_token("me@gmail.com")}
            )  # fmt: skip
        if url == SEND_URL:
            self.sent.append(message_from_bytes(data, policy=default))
            if isinstance(self.send_result, Exception):
                raise self.send_result
            return reply({"id": "gmail-1"}) if self.send_result is None else self.send_result
        return reply({})


class GmailClientTests(SimpleTestCase):
    client_ = GmailClient(**GOOGLE)

    def send_with(self, **options):
        from email.message import EmailMessage

        with patch(POST, **options):
            return self.client_.send("token", EmailMessage())

    def test_only_uncertain_failures_are_reported_as_unknown(self):
        def error(status, reason=None):
            return {"return_value": reply({"error": {"errors": [{"reason": reason}]}}, status)}

        cases = [
            ({"side_effect": requests.ConnectTimeout()}, GmailError),
            ({"side_effect": requests.ReadTimeout()}, DeliveryUnknown),
            ({"side_effect": requests.ConnectionError()}, DeliveryUnknown),
            (error(503), DeliveryUnknown),
            (error(400), GmailError),
            (error(401), GmailAuthError),
            (error(403, "rateLimitExceeded"), GmailError),
            (error(403, "insufficientPermissions"), GmailAuthError),
        ]
        for options, expected in cases:
            with self.assertRaises(expected) as caught:
                self.send_with(**options)
            self.assertIs(type(caught.exception), expected, options)

    def test_asks_only_to_send(self):
        query = parse_qs(urlsplit(self.client_.authorization_url("state", "verifier")).query)
        self.assertEqual(query["scope"], [f"openid email {SEND_SCOPE}"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertNotIn("top-secret", str(query))

    def test_missing_permission(self):
        answer = reply({"scope": "openid", "refresh_token": "r", "id_token": id_token("a@b.com")})
        with patch(POST, return_value=answer), self.assertRaisesMessage(GmailError, "tick the box"):
            self.client_.exchange_code("code", "verifier")


@override_settings(LOCAL_SINGLE_USER_MODE=True, GOOGLE_OAUTH=GOOGLE, AI_PROVIDERS={"groq": {"api_key": "k", "model": "m"}})
class OutreachTests(APITestCase):
    url = "/api/outreach/"

    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        overrides = override_settings(MEDIA_ROOT=media)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.google = FakeGoogle()
        patcher = patch(POST, self.google)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.user = get_local_user()
        self.user.profile.full_name = "Asha Example"
        self.user.profile.save()
        self.job = make_job(title="Django Developer", description="Python, Kafka and Kubernetes")
        self.resume = make_resume(self.user, parsed_data=SOURCE, reviewed_at=timezone.now(), original_filename="Asha CV.pdf")
        self.resume.file.save("a.pdf", ContentFile(b"%PDF original"))
        refresh_matches(self.user)
        self.contact = self.make_contact("Ravi Sample", "ravi@example.com")

    def make_contact(self, name, email, kind="hr", status="verified"):
        return Contact.objects.create(
            owner=self.user, company=self.job.company, name=name, email=email, contact_type=kind,
            verification_status=status, discovered_at=timezone.now(),
        )  # fmt: skip

    def draft(self, contact=None):
        body = {"job": str(self.job.pk), "contact": str((contact or self.contact).pk)}
        return self.client.post(self.url, body, format="json")

    def connect(self):
        url = self.client.post("/api/gmail/").json()["url"]
        state = parse_qs(urlsplit(url).query)["state"][0]
        return self.client.get("/api/gmail/callback/", {"state": state, "code": "abc"}), state

    def send(self, email, **values):
        body = {"confirmed": True, "updated_at": email["updated_at"]} | values
        return self.client.post(f"{self.url}{email['id']}/send/", body, format="json")

    def test_connect_and_disconnect(self):
        self.assertFalse(self.client.get("/api/gmail/").json()["connected"])
        response, state = self.connect()
        self.assertEqual(response["Location"], "/settings?gmail=connected")
        status = self.client.get("/api/gmail/")
        self.assertEqual((status.json()["connected"], status.json()["email"]), (True, "me@gmail.com"))
        self.assertNotIn("refresh", status.content.decode())
        self.assertNotIn("refresh-me", GmailAccount.objects.get().encrypted_token)
        # The state works once, and a made-up one never does.
        for value in (state, "", "made-up"):
            again = self.client.get("/api/gmail/callback/", {"state": value, "code": "abc"})
            self.assertEqual(again["Location"], "/settings?gmail=failed")
        self.assertTrue(self.client.delete("/api/gmail/").json()["revoked"])
        self.assertFalse(GmailAccount.objects.exists())

    def test_test_email_goes_only_to_the_connected_account(self):
        self.assertEqual(self.client.post("/api/gmail/test/").status_code, 502)
        self.connect()
        self.assertEqual(self.client.post("/api/gmail/test/").json(), {"email": "me@gmail.com"})
        self.assertEqual([m["To"] for m in self.google.sent], ["me@gmail.com"])
        self.google.send_result = requests.ReadTimeout()
        self.assertIn("may or may not", str(self.client.post("/api/gmail/test/").json()))
        self.assertFalse(OutreachEmail.objects.exists() or Application.objects.exists())

    def test_cancelled_and_expired_sign_in(self):
        for change, params, result in [
            ({}, {"error": "access_denied"}, "cancelled"),
            ({"pending_since": timezone.now() - timedelta(minutes=11)}, {"code": "abc"}, "failed"),
        ]:
            url = self.client.post("/api/gmail/").json()["url"]
            GmailAccount.objects.update(**change) if change else None
            state = parse_qs(urlsplit(url).query)["state"][0]
            response = self.client.get("/api/gmail/callback/", {"state": state, **params})
            self.assertEqual(response["Location"], f"/settings?gmail={result}")
        self.assertFalse(self.client.get("/api/gmail/").json()["connected"])

    def test_draft_edit_approve_and_send(self):
        self.connect()
        response = self.draft()
        email = response.json()
        self.assertEqual((response.status_code, email["kind"], email["attachment_filename"]), (201, "hr", "Asha CV.pdf"))
        self.assertIn("Hi Ravi,", email["body"])
        self.assertNotIn("Kubernetes", email["body"])
        self.assertIn("Python, Django and Kafka", email["body"])  # The resume's order, not alphabetical.
        self.assertEqual(email["warnings"], [])
        self.assertEqual(self.draft().status_code, 200)  # The same draft again.
        self.assertEqual(self.google.sent, [])

        changed = self.client.patch(
            f"{self.url}{email['id']}/", {"subject": "Hello", "body": "I have used Kubernetes for 9 years."}, format="json"
        ).json()
        self.assertEqual(len(changed["warnings"]), 2)
        # Approval covers only the text that was shown.
        self.assertEqual(self.send(email).status_code, 409)
        self.assertEqual(self.send(changed, confirmed=False).status_code, 400)
        self.assertEqual(self.google.sent, [])

        sent = self.send(changed).json()
        self.assertEqual((sent["status"], sent["error_message"]), ("sent", ""))
        message = self.google.sent[0]
        self.assertEqual((message["To"], message["Subject"]), ("Ravi Sample <ravi@example.com>", "Hello"))
        self.assertEqual(message["From"], "Asha Example <me@gmail.com>")
        self.assertIn("9 years", message.get_body().get_content())
        attachment = next(message.iter_attachments())
        self.assertEqual((attachment.get_filename(), attachment.get_content()), ("Asha CV.pdf", b"%PDF original"))
        application = Application.objects.get()
        self.assertEqual((application.status, application.contact), ("hr_contacted", self.contact))
        self.assertIsNone(application.applied_at)

        # Sent emails are history: they cannot be sent again, changed or deleted.
        self.assertEqual(self.send(sent).status_code, 409)
        self.assertEqual(self.client.patch(f"{self.url}{email['id']}/", {"body": "x"}, format="json").status_code, 409)
        self.assertEqual(self.client.delete(f"{self.url}{email['id']}/").status_code, 409)
        self.assertEqual(len(self.google.sent), 1)
        self.assertEqual(len(self.draft().json()["previous_emails"]), 1)
        self.contact.delete()
        self.assertEqual(self.client.get(f"{self.url}{email['id']}/").json()["recipient_email"], "ravi@example.com")

    def test_referral_uses_tailored_resume_and_keeps_applied_status(self):
        self.connect()
        self.client.put(f"/api/jobs/{self.job.pk}/application/", {"status": "applied"}, format="json")
        body = {"job": str(self.job.pk), "resume": str(self.resume.pk), "use_ai": False}
        version = self.client.post("/api/tailored-resumes/", body, format="json").json()
        self.client.post(f"/api/tailored-resumes/{version['id']}/finalize/", {"confirmed": True}, format="json")
        email = self.draft(self.make_contact("Dev Sample", "dev@example.com", "employee", "public")).json()
        self.assertEqual((email["kind"], email["attachment"]["type"]), ("referral", "tailored"))
        self.assertIn("have applied for", email["body"])
        self.assertEqual(self.send(email).json()["status"], "sent")
        self.assertTrue(next(self.google.sent[0].iter_attachments()).get_content().startswith(b"%PDF"))
        self.assertEqual(Application.objects.get().status, "applied")

    def test_unusable_contacts_are_refused(self):
        self.connect()
        for status in ("unverified", "invalid"):
            contact = self.make_contact("X Y", f"{status}@example.com", status=status)
            self.assertEqual(self.draft(contact).status_code, 400)
        elsewhere = make_job()
        response = self.client.post(self.url, {"job": str(elsewhere.pk), "contact": str(self.contact.pk)}, format="json")
        self.assertEqual(response.status_code, 400)
        email = self.draft().json()
        self.contact.verification_status = "invalid"  # Checked again after the draft was written.
        self.contact.save()
        self.assertEqual(self.send(email).status_code, 400)
        self.assertEqual(self.google.sent, [])

    def test_failures(self):
        email = self.draft().json()
        failed = self.send(email).json()
        self.assertEqual(failed["status"], "failed")
        self.assertIn("Connect your Gmail", failed["error_message"])

        self.connect()
        self.google.send_result = requests.ReadTimeout()
        unknown = self.send(failed).json()
        self.assertEqual((unknown["status"], unknown["error_message"]), ("failed", UNKNOWN))
        self.assertEqual(len(self.google.sent), 1)  # Never retried automatically.
        self.assertFalse(Application.objects.exists())

        with patch("apps.outreach.services.build_message", side_effect=ValueError), self.assertLogs(level="ERROR"):
            unknown = self.send(unknown).json()
        self.assertIn("was not sent", unknown["error_message"])

        self.google.token = reply({"error": "invalid_grant"}, 400)
        expired = self.send(unknown).json()
        self.assertIn("Connect Gmail again", expired["error_message"])
        self.assertTrue(self.client.get("/api/gmail/").json()["needs_reconnect"])
        self.assertEqual(len(self.google.sent), 1)

    def test_no_second_send_while_sending(self):
        self.connect()
        email = self.draft().json()
        OutreachEmail.objects.update(status="sending", approved_at=timezone.now())
        self.assertEqual(self.send(email).status_code, 409)
        OutreachEmail.objects.update(updated_at=timezone.now() - timedelta(minutes=6))
        self.assertEqual(self.client.get(self.url).json()[0]["error_message"], UNKNOWN)
        self.assertEqual(self.google.sent, [])

    def test_checks_before_sending(self):
        self.connect()
        email = self.draft().json()
        url = f"{self.url}{email['id']}/"
        self.assertEqual(self.client.patch(url, {"subject": "a\r\nBcc: x@example.com"}, format="json").status_code, 400)
        email = self.client.patch(url, {"body": "Hi [Your Name]"}, format="json").json()
        self.assertEqual(self.send(email).status_code, 400)
        email = self.client.patch(url, {"body": "Hi"}, format="json").json()
        with override_settings(OUTREACH_DAILY_LIMIT=0):
            self.assertIn("limit", self.send(email).json()["error"]["details"])
        self.resume.delete()
        self.assertIn("deleted", str(self.send(email).json()))
        email = self.client.patch(url, {"attachment": None}, format="json").json()
        self.assertEqual(self.send(email).json()["status"], "sent")
        self.assertEqual(list(self.google.sent[0].iter_attachments()), [])

    def test_ai_text_is_checked_and_not_saved(self):
        email = self.draft().json()

        def suggest(*paragraphs):
            with patch.object(GroqProvider, "generate_json", return_value={"paragraphs": list(paragraphs)}) as self.ai:
                return self.client.post(f"{self.url}{email['id']}/suggest/")

        good = suggest(
            f"I am interested in the Django Developer role at {self.job.company.name}. I built REST APIs in Django, "
            "cutting response time by 18%.",
            "My resume is attached. Is the role still open?",
        )
        self.assertEqual(good.status_code, 200, good.content)
        self.assertTrue(good.json()["body"].startswith("Hi Ravi,\n\nI am interested"))
        self.assertEqual(self.client.get(f"{self.url}{email['id']}/").json()["body"], email["body"])
        prompt = self.ai.call_args.kwargs["user"]
        for private in ("Ravi", "ravi@example.com", "Asha", "asha@example.com", "98765", "github.com/asha"):
            self.assertNotIn(private, prompt)

        for text, reason in [
            ("I have worked with Kubernetes.", "Kubernetes"),
            ("I have 8 years of experience.", "8 years"),
            ("I led a team.", "led"),
            ("I worked at Google.", "Google"),
            ("Regards, [Your Name]", "placeholder"),
            ("See www.example.com", "link"),
            ("My resume is attached.", "does not ask"),
        ]:
            response = suggest(text)
            self.assertEqual(response.status_code, 502, text)
            self.assertIn(reason, response.json()["error"]["message"])

    def test_not_set_up(self):
        with override_settings(GOOGLE_OAUTH=GOOGLE | {"client_id": ""}, AI_PROVIDERS={"groq": {"api_key": "", "model": "m"}}):
            self.assertFalse(self.client.get("/api/gmail/").json()["configured"])
            self.assertIn("GOOGLE_CLIENT_ID", str(self.client.post("/api/gmail/").json()))
            email = self.draft().json()
            self.assertIn("GOOGLE_CLIENT_ID", self.send(email).json()["error_message"])
            self.assertIn("GROQ_API_KEY", str(self.client.post(f"{self.url}{email['id']}/suggest/").json()))

    def test_other_users_emails_are_hidden(self):
        email = self.draft().json()
        OutreachEmail.objects.update(owner=User.objects.create(username="other"))
        self.assertEqual(self.client.get(self.url).json(), [])
        self.assertEqual(self.client.get(f"{self.url}{email['id']}/").status_code, 404)
        self.assertEqual(self.send(email).status_code, 404)
        self.assertEqual(self.client.post("/api/gmail/", HTTP_ORIGIN="https://evil.example").status_code, 403)
