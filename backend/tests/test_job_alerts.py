import base64
from email.message import EmailMessage
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from apps.jobs.models import Job
from apps.outreach.models import GmailAccount
from integrations.gmail.client import MESSAGES_URL, READ_SCOPE, SEND_SCOPE
from integrations.gmail.job_alerts import SENDER, read_alert

from .factories import make_job
from .test_outreach import GOOGLE, POST, FakeGoogle, id_token, reply

GET = "integrations.gmail.client.requests.get"


def card(number, title, place):
    """The parts of LinkedIn's layout that matter: nested links to the job, then one line of details."""
    link = f'<a href="https://www.linkedin.com/comm/jobs/view/{number}/?trackingId=x&amp;otpToken=secret">'
    return f"""<tr><td>{link}<img alt="Logo"></a></td><td>{link}<table><tr><td>{link} {title} </a></td></tr>
      <tr><td><p> {place} </p></td></tr><tr><td><p> Easy Apply </p></td></tr></table></a></td></tr>"""


def alert(*cards, sender=f"LinkedIn Job Alerts <{SENDER}>"):
    message = EmailMessage()
    message["From"], message["Subject"] = sender, "Acme and other jobs"
    message.set_content("text")
    more = '<a href="https://www.linkedin.com/comm/jobs/search-results/?x=1"><span>View jobs</span></a><p>Footer · x</p>'
    message.add_alternative(f"<table><h1>Hi Asha</h1>{''.join(cards)}</table>{more}", subtype="html")
    return message.as_bytes()


ACME = card(1, "Python &amp; Django Developer", "Acme &middot; Pune (On-site)")
BETA = card(2, "SDE - 2", "Beta - The Studio &middot; Bengaluru")


class ReadAlertTests(SimpleTestCase):
    def test_reads_each_card(self):
        first, second = read_alert(alert(ACME, BETA))
        self.assertEqual(
            (first.title, first.company, first.location, first.work_mode),
            ("Python & Django Developer", "Acme", "Pune", "onsite"),
        )
        self.assertEqual(first.url, "https://www.linkedin.com/jobs/view/1")  # No sign-in token.
        self.assertEqual((second.company, second.location, second.work_mode), ("Beta - The Studio", "Bengaluru", ""))

    def test_ignores_other_senders_and_unknown_layouts(self):
        self.assertEqual(read_alert(alert(ACME, sender=f'"{SENDER}" <x@evil.example>')), [])
        self.assertEqual(read_alert(alert("<p>New layout</p>")), [])
        self.assertEqual(read_alert(alert(card(3, "Engineer", "No separator"))), [])
        self.assertEqual(read_alert(b""), [])


@override_settings(LOCAL_SINGLE_USER_MODE=True, GOOGLE_OAUTH=GOOGLE)
class ImportAlertsTests(APITestCase):
    url = "/api/jobs/import-alerts/"

    def setUp(self):
        self.google = FakeGoogle()
        self.emails = {"m1": alert(ACME, BETA)}
        self.asked = []
        for target, fake in ((POST, self.google), (GET, self.get)):
            patcher = patch(target, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def get(self, url, params=None, **kwargs):
        self.asked.append((url, params))
        if url == MESSAGES_URL:
            return reply({"messages": [{"id": key} for key in self.emails]} if self.emails else {})
        return reply({"raw": base64.urlsafe_b64encode(self.emails[url.rsplit("/", 1)[1]]).decode().rstrip("=")})

    def connect(self, read=True, granted=True):
        scope = f"openid {SEND_SCOPE}" + (f" {READ_SCOPE}" if granted else "")
        self.google.token = reply(
            {"access_token": "a", "refresh_token": "r", "scope": scope, "id_token": id_token("me@gmail.com")}
        )
        query = parse_qs(urlsplit(self.client.post("/api/gmail/", {"read": read}, format="json").json()["url"]).query)
        self.client.get("/api/gmail/callback/", {"state": query["state"][0], "code": "abc"})
        return query["scope"][0]

    def test_import_adds_new_jobs_once(self):
        self.connect()
        self.emails["m2"] = alert(BETA)
        self.emails["m3"] = alert("<p>New layout</p>")
        result = self.client.post(self.url).json()
        self.assertEqual(result, {"emails": 3, "found": 2, "created": 2, "unreadable": 1})
        self.assertIn(f"from:{SENDER}", self.asked[0][1]["q"])
        listed = self.client.get("/api/jobs/").json()["results"]
        self.assertEqual({(j["source"], j["application_status"]) for j in listed}, {("LinkedIn", None)})
        source = self.client.get("/api/job-sources/").json()[0]
        self.assertEqual((source["collector"], source["is_active"], source["active_jobs"]), ("manual", False, 2))

        # The user adds a description; importing again keeps it.
        body = {"url": "https://www.linkedin.com/jobs/view/1", "title": "Python Developer", "company": "Acme", "description": "Django"}
        self.assertEqual(self.client.post("/api/jobs/", body, format="json").status_code, 200)
        self.assertEqual(self.client.post(self.url).json()["created"], 0)
        self.assertEqual(Job.objects.get(title="Python Developer").description, "Django")

    def test_job_already_on_the_company_board_is_not_repeated(self):
        self.connect()
        job = make_job(title="SDE - 2")
        job.company.name, job.company.normalized_name = "Beta - The Studio", "beta the studio"
        job.company.save()
        self.assertEqual(self.client.post(self.url).json()["created"], 1)

    def test_reading_is_optional_and_remembered(self):
        self.assertNotIn(READ_SCOPE, self.connect(read=False, granted=False))
        self.assertFalse(self.client.get("/api/gmail/").json()["can_read"])
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 502)
        self.assertIn("Allow it in Settings", response.json()["error"]["message"])
        self.assertEqual(self.asked, [])
        self.connect(granted=False)  # Asked, but the box was not ticked.
        self.assertFalse(self.client.get("/api/gmail/").json()["can_read"])
        self.connect()
        self.assertIn(READ_SCOPE, self.connect(read=False))  # Reconnecting after 7 days asks again.

    def test_failures(self):
        self.connect()
        for answer, text, expired in (
            (reply({"error": {"errors": [{"reason": "insufficientPermissions"}]}}, 403), "did not allow reading", False),
            (reply({}, 500), "Try again later", False),
            (reply({}, 401), "Connect Gmail again", True),
        ):
            with patch(GET, return_value=answer):
                response = self.client.post(self.url)
            self.assertEqual(response.status_code, 502)
            self.assertIn(text, response.json()["error"]["message"])
            self.assertEqual(GmailAccount.objects.get().needs_reconnect, expired)
        self.assertFalse(Job.objects.exists())
