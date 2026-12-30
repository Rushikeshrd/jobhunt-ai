from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

import requests
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.jobs.models import Job, JobSource
from apps.jobs.normalize import contains_term, find_experience, normalize_company, normalize_url
from apps.jobs.services import CollectedTooRecently, collect_source
from integrations.job_sources import COLLECTORS
from integrations.job_sources.base import JobPosting, SourceError, get_json, html_to_text


class NormalizeTests(SimpleTestCase):
    def test_url(self):
        self.assertEqual(
            normalize_url("http://WWW.Example.com/jobs/1/?utm_source=x&gh_jid=5&gh_src=y#apply"),
            "https://example.com/jobs/1?gh_jid=5",
        )
        for bad in ("javascript:alert(1)", "/jobs/1", ""):
            with self.assertRaises(ValueError):
                normalize_url(bad)

    def test_company(self):
        self.assertEqual(normalize_company("Acme Systems Pvt. Ltd."), normalize_company("ACME Systems"))
        self.assertNotEqual(normalize_company("Acme Labs"), normalize_company("Acme Systems"))

    def test_terms_match_whole_words(self):
        self.assertTrue(contains_term("Senior SDE-2", ["sde"]))
        self.assertFalse(contains_term("Indiana, US", ["India"]))
        self.assertTrue(contains_term("Anything", []))

    def test_experience(self):
        cases = {
            "3-5 years of experience in Java": (3, 5),
            "Experience: 2 to 4 yrs": (2, 4),
            "5+ years of professional software development experience": (5, None),
            "We were founded 10 years ago": (None, None),
            "Our team has 20 years of experience.\n• 2+ years experience with Go": (2, None),
            "• 3–5 years in backend development": (3, 5),
            "• Strong C++ skills (3+ years)": (3, None),
            "We are looking for an engineer with 6+ years of experience": (6, None),
            "During 15 years of implementing marketplaces, we built experience": (None, None),
            "For over 40 years, our experience has helped": (None, None),
            "A 4 year degree": (None, None),
            "• A 4 year degree": (None, None),
            "": (None, None),
        }
        for text, expected in cases.items():
            self.assertEqual(find_experience(text), expected, text)

    def test_html_to_text(self):
        html = "<p>Hello&nbsp;<b>there</b></p><script>bad()</script><ul><li><p>One</p></li><li>Two</li></ul>"
        self.assertEqual(html_to_text(html), "Hello there\n\n• One\n• Two")
        self.assertEqual(html_to_text("&lt;p&gt;A &amp;amp; B&lt;/p&gt;", escaped=True), "A & B")


BOARD = {"company": "Acme", "board": "acme"}


class CollectorTests(SimpleTestCase):
    def fetch(self, key, config, payload):
        collector = COLLECTORS[key](config)
        with patch(f"integrations.job_sources.{key}.get_json", return_value=payload):
            return collector, list(collector.fetch())

    def test_greenhouse(self):
        item = {
            "id": 1,
            "title": " Engineer ",
            "absolute_url": "https://boards.example/1",
            "location": {"name": "Remote, India"},
            "content": "&lt;p&gt;Build things&lt;/p&gt;",
            "first_published": "2026-12-01T10:00:00-05:00",
            "pay_input_ranges": [{"min_cents": 100000, "max_cents": 200000, "currency_type": "USD"}],
        }
        collector, (job,) = self.fetch("greenhouse", BOARD, {"jobs": [item, {"id": 2}]})
        self.assertEqual((job.title, job.company, job.description), ("Engineer", "Acme", "Build things"))
        self.assertEqual((job.work_mode, job.salary_min, job.salary_max), ("remote", 1000, 2000))
        self.assertEqual(collector.skipped, 1)

    def test_lever(self):
        item = {
            "id": "a",
            "text": "Engineer",
            "hostedUrl": "https://lever.example/a",
            "categories": {"location": "Pune", "allLocations": ["Pune", "Noida"]},
            "country": "IN",
            "workplaceType": "onsite",
            "createdAt": 1786469891368,
            "descriptionPlain": "Intro",
            "lists": [{"text": "Needs", "content": "<li>Python</li>"}],
            "salaryRange": {"min": 0, "max": 0, "currency": "INR", "interval": "per-year-salary"},
        }
        _, (job,) = self.fetch("lever", BOARD, [item])
        self.assertEqual((job.location, job.work_mode), ("Pune; Noida, India", "onsite"))
        self.assertEqual((job.salary_min, job.salary_currency), (None, ""))
        self.assertIn("• Python", job.description)

    @patch("integrations.job_sources.himalayas.PAUSE_SECONDS", 0)
    def test_himalayas(self):
        item = {
            "guid": "https://himalayas.app/x",
            "title": "Engineer",
            "companyName": "Acme",
            "applicationLink": "https://himalayas.app/x",
            "locationRestrictions": ["India"],
            "pubDate": 1798643173,
            "expiryDate": 1803827173,
            "minSalary": 100,
            "currency": "USD",
            "salaryPeriod": "annual",
        }
        _, jobs = self.fetch("himalayas", {"queries": ["a", "b"]}, {"jobs": [item]})
        self.assertEqual(len(jobs), 2)  # One short page per query, so no second page.
        self.assertEqual((jobs[0].location, jobs[0].salary_period), ("Remote, India", "year"))
        self.assertIsNotNone(jobs[0].expires_at)

    def test_unexpected_format(self):
        for key, config in (("greenhouse", BOARD), ("lever", BOARD), ("himalayas", {"queries": ["a"]})):
            with self.assertRaises(SourceError):
                self.fetch(key, config, {"error": "x"})


class HttpTests(SimpleTestCase):
    def test_failures_become_source_errors(self):
        def response(status, body=b"{}"):
            result = requests.Response()
            result.status_code = status
            result.raw = BytesIO(body)
            return result

        cases = [
            (response(404), "missing board"),
            (response(429), "limiting requests"),
            (response(302), "HTTP 302"),
            (response(200, b"<html>"), "unexpected format"),
            (requests.Timeout(), "too long"),
            (requests.ConnectionError(), "Could not connect"),
        ]
        for outcome, message in cases:
            with patch("integrations.job_sources.base.requests.get", side_effect=[outcome]):
                with self.assertRaisesMessage(SourceError, message):
                    get_json("https://x.example", "X", not_found="missing board")


def posting(number=1, **values):
    defaults = {
        "external_id": str(number),
        "title": "Backend Engineer",
        "company": "Acme",
        "url": f"https://x.example/{number}",
        "location": "Pune, India",
        "description": "3+ years of experience",
    }
    return JobPosting(**(defaults | values))


def make_source(collector="lever", **values):
    config = BOARD if collector != "himalayas" else {"queries": ["python"]}
    defaults = {"slug": collector, "name": "Acme", "collector": collector, "config": config}
    return JobSource.objects.create(**(defaults | values))


def collect(source, *postings, error=None, force=True):
    def fetch(self):
        yield from postings
        if error:
            raise error

    with patch.object(COLLECTORS[source.collector], "fetch", fetch):
        return collect_source(source, force=force)


class CollectSourceTests(TestCase):
    def test_create_then_update_without_duplicates(self):
        source = make_source()
        collect(source, posting(), posting())
        self.assertEqual(source.last_result["created"], 1)
        collect(source, posting(title="Senior Backend Engineer"))
        job = Job.objects.get()
        self.assertEqual((job.title, job.experience_min_years), ("Senior Backend Engineer", 3))
        self.assertIsNotNone(source.last_succeeded_at)

    def test_filters(self):
        source = make_source(config=BOARD | {"title_keywords": ["engineer"], "locations": ["India"]})
        collect(source, posting(1), posting(2, title="Accountant"), posting(3, location="Texas"))
        self.assertEqual((source.last_result["created"], source.last_result["filtered"]), (1, 2))

    def test_missing_job_is_closed_and_can_reopen(self):
        source = make_source()
        collect(source, posting(1), posting(2))
        collect(source, posting(1))
        self.assertFalse(Job.objects.get(external_id="2").is_active)
        collect(source, posting(1), posting(2))
        self.assertTrue(Job.objects.get(external_id="2").is_active)

    def test_failure_is_recorded_and_closes_nothing(self):
        source = make_source()
        collect(source, posting(1), posting(2))
        succeeded = source.last_succeeded_at
        collect(source, posting(1), error=SourceError("Source is down."))
        source.refresh_from_db()
        self.assertEqual((source.last_error, source.last_succeeded_at), ("Source is down.", succeeded))
        self.assertEqual(Job.objects.filter(is_active=True).count(), 2)

    def test_one_bad_posting_does_not_stop_the_rest(self):
        source = make_source()
        collect(source, posting(1, url="javascript:alert(1)"), posting(2))
        self.assertEqual((source.last_result["failed"], source.last_result["created"]), (1, 1))

    def test_same_url_from_two_sources(self):
        collect(make_source(), posting(1))
        other = make_source("greenhouse")
        collect(other, posting(9, url="http://www.x.example/1/?utm_source=a"))
        self.assertEqual(other.last_result["duplicates"], 1)
        self.assertEqual(Job.objects.count(), 1)

    def test_employer_board_wins_over_aggregator(self):
        aggregator = make_source("himalayas")
        copy = posting(5, company="ACME Pvt Ltd", title="backend engineer", url="https://himalayas.app/5")
        collect(aggregator, copy)
        collect(make_source(), posting(1))
        collect(aggregator, copy)
        self.assertEqual(Job.objects.get(is_active=True).source.collector, "lever")

    def test_aggregator_jobs_close_on_expiry_not_absence(self):
        source = make_source("himalayas")
        collect(source, posting(1), posting(2, title="Other Engineer", expires_at=timezone.now() - timedelta(days=1)))
        collect(source)
        self.assertEqual(Job.objects.get(is_active=True).external_id, "1")

    def test_minimum_interval(self):
        source = make_source()
        collect(source, posting(), force=False)
        with self.assertRaises(CollectedTooRecently):
            collect(source, posting(), force=False)

    def test_command_continues_after_a_failed_source(self):
        make_source(name="A")
        make_source("greenhouse", name="B")
        with (
            patch.object(COLLECTORS["lever"], "fetch", side_effect=SourceError("down")),
            patch.object(COLLECTORS["greenhouse"], "fetch", return_value=iter([posting()])),
            self.assertRaisesMessage(CommandError, "lever"),
        ):
            call_command("collect_jobs", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(Job.objects.count(), 1)

    def test_starter_sources_have_valid_settings_and_run_twice(self):
        from apps.jobs.serializers import CONFIG_SERIALIZERS

        call_command("add_starter_sources", stdout=StringIO())
        call_command("add_starter_sources", stdout=StringIO())
        for source in JobSource.objects.all():
            CONFIG_SERIALIZERS[source.collector](data=source.config).is_valid(raise_exception=True)
        self.assertEqual(JobSource.objects.count(), 10)


@override_settings(LOCAL_SINGLE_USER_MODE=True)
class JobApiTests(APITestCase):
    def test_list_search_and_detail(self):
        source = make_source()
        collect(source, posting(1), posting(2, title="Data Engineer", location="Delhi"))
        self.assertEqual(self.client.get("/api/jobs/").json()["count"], 2)
        found = self.client.get("/api/jobs/", {"search": "backend pune acme", "source": str(source.pk)}).json()
        self.assertEqual([j["title"] for j in found["results"]], ["Backend Engineer"])
        self.assertNotIn("description", found["results"][0])
        detail = self.client.get(f"/api/jobs/{found['results'][0]['id']}/").json()
        self.assertEqual((detail["source"], detail["description"]), ("Lever", "3+ years of experience"))
        self.assertEqual(self.client.get("/api/jobs/?source=bad").status_code, 400)

    def test_add_source(self):
        body = {"collector": "lever", "config": {"company": "Acme", "board": "acme"}}
        with patch.object(COLLECTORS["lever"], "fetch", return_value=iter([])):
            created = self.client.post("/api/job-sources/", body, format="json")
            again = self.client.post("/api/job-sources/", body, format="json")
        self.assertEqual((created.status_code, created.json()["name"]), (201, "Acme"))
        self.assertIn("already", again.json()["error"]["details"]["config"]["board"][0])

    def test_rejects_unknown_or_unsafe_board(self):
        body = {"collector": "lever", "config": {"company": "Acme", "board": "../admin"}}
        self.assertEqual(self.client.post("/api/job-sources/", body, format="json").status_code, 400)
        body["config"]["board"] = "acme"
        with patch.object(COLLECTORS["lever"], "fetch", side_effect=SourceError("No such board")):
            response = self.client.post("/api/job-sources/", body, format="json")
        self.assertEqual(response.json()["error"]["details"]["config"]["board"], ["No such board"])
        self.assertFalse(JobSource.objects.exists())

    def test_edit_filters_and_pause(self):
        source = make_source(slug="lever-acme")
        url = f"/api/job-sources/{source.pk}/"
        body = {"is_active": False, "config": BOARD | {"title_keywords": ["sde"]}}
        response = self.client.patch(url, body, format="json")
        self.assertEqual(response.json()["config"]["title_keywords"], ["sde"])
        self.assertEqual(self.client.post(f"{url}collect/").status_code, 404)
        moved = self.client.patch(url, {"config": BOARD | {"board": "other"}}, format="json")
        self.assertEqual(moved.status_code, 400)

    def test_collect_and_cooldown(self):
        source = make_source()
        url = f"/api/job-sources/{source.pk}/collect/"
        with patch.object(COLLECTORS["lever"], "fetch", return_value=iter([posting()])):
            response = self.client.post(url)
        self.assertEqual((response.status_code, response.json()["active_jobs"]), (200, 1))
        self.assertEqual(self.client.post(url).status_code, 409)
