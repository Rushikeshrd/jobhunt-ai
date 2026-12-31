from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

import requests
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.jobs.models import Job, JobSource
from apps.jobs.normalize import contains_term, find_experience, normalize_company, normalize_url, site_url
from apps.jobs.serializers import CONFIG_SERIALIZERS
from apps.jobs.services import CollectedTooRecently, collect_source
from apps.profiles.services import get_local_user
from integrations.job_sources import COLLECTORS
from integrations.job_sources.base import JobPosting, NotFound, SourceError, get_json, html_to_text


class NormalizeTests(SimpleTestCase):
    def test_url(self):
        self.assertEqual(
            normalize_url("http://WWW.Example.com/jobs/1/?utm_source=x&gh_jid=5&gh_src=y#apply"),
            "https://example.com/jobs/1?gh_jid=5",
        )
        for bad in ("javascript:alert(1)", "/jobs/1", ""):
            with self.assertRaises(ValueError):
                normalize_url(bad)

    def test_site_url(self):
        linkedin = "https://www.linkedin.com/jobs/view/4123"
        naukri = "https://www.naukri.com/job-listings-python-developer-acme-pune-3-to-5-years-0101"
        cases = {
            "https://www.linkedin.com/jobs/search/?currentJobId=4123&keywords=python": linkedin,
            "https://in.linkedin.com/jobs/view/python-developer-at-acme-4123?trk=x": linkedin,
            "https://www.linkedin.com/jobs/view/4123/": linkedin,
            f"{naukri}?src=jobsearch&sid=17": naukri,
            "https://notlinkedin.com/jobs/view/4123?a=1": "https://notlinkedin.com/jobs/view/4123?a=1",
        }
        for url, expected in cases.items():
            self.assertEqual(site_url(url), expected)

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
WORKDAY = {"company": "Acme", "board": "acme.wd5/Jobs"}
ORACLE = {"company": "Acme", "board": "acme.fa.us2/CX_1"}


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

    def test_ashby(self):
        salary = {"compensationType": "Salary", "interval": "1 YEAR", "currencyCode": "INR", "minValue": 1, "maxValue": 2}
        india = {"postalAddress": {"addressCountry": "India"}}
        item = {
            "id": "a",
            "title": "Engineer",
            "jobUrl": "https://ashby.example/a",
            "location": "Bangalore HQ",
            "address": india,
            "secondaryLocations": [{"location": "India", "address": india}],
            "workplaceType": "OnSite",
            "publishedAt": "2026-12-01T10:00:00.000+00:00",
            "descriptionHtml": "<ul><li>Python</li></ul>",
            "compensation": {"compensationTiers": [{}], "summaryComponents": [{"compensationType": "Bonus"}, salary]},
        }
        tiers = item | {"id": "b", "compensation": {"compensationTiers": [{}, {}], "summaryComponents": [salary]}}
        hidden = item | {"id": "c", "isListed": False}
        _, (job, tiered) = self.fetch("ashby", BOARD, {"jobs": [item, tiers, hidden]})
        self.assertEqual((job.location, job.work_mode), ("Bangalore HQ, India; India", "onsite"))
        self.assertEqual((job.salary_min, job.salary_max, job.salary_period), (1, 2, "year"))
        self.assertIsNone(tiered.salary_min)
        self.assertIn("• Python", job.description)

    def test_smartrecruiters(self):
        def item(number):
            place = {"fullLocation": "Pune, , India", "hybrid": True}
            return {"id": str(number), "name": "Engineer", "location": place, "releasedDate": "2026-12-23T09:02:34.025Z"}

        pages = [{"totalFound": 101, "content": [item(n) for n in range(100)]}, {"totalFound": 101, "content": [item(100)]}]
        collector = COLLECTORS["smartrecruiters"](BOARD | {"country": "IN"})
        detail = {"jobAd": {"sections": {"jobDescription": {"title": "Role", "text": "<p>Build</p>"}}}}
        with patch("integrations.job_sources.smartrecruiters.get_json", side_effect=[*pages, detail, NotFound("gone")]) as get:
            jobs = list(collector.fetch())
            self.assertTrue(collector.complete(jobs[0]))
            self.assertFalse(collector.complete(jobs[1]))
        self.assertEqual(len(jobs), 101)
        self.assertEqual(get.call_args_list[1].kwargs["params"], {"limit": 100, "offset": 100, "country": "in"})
        self.assertEqual((jobs[0].location, jobs[0].work_mode, jobs[0].description), ("Pune, India", "hybrid", "Role\nBuild"))

    def test_smartrecruiters_unknown_company_and_too_many_jobs(self):
        collector = COLLECTORS["smartrecruiters"](BOARD)
        with patch("integrations.job_sources.smartrecruiters.get_json", return_value={"totalFound": 0, "content": []}):
            self.assertEqual(list(collector.fetch()), [])  # Fine for a company that is not hiring now.
            with self.assertRaisesMessage(SourceError, "Check the name"):
                collector.check()
        with patch("integrations.job_sources.smartrecruiters.get_json", return_value={"totalFound": 5000, "content": []}):
            with self.assertRaisesMessage(SourceError, "country code"):
                list(collector.fetch())

    def test_workday(self):
        india = {"descriptor": "India", "id": "in", "count": 21}
        facets = [
            {"facetParameter": "country", "values": [india, {"descriptor": "Indiana", "id": "us", "count": 9}]},
            {"facetParameter": "group", "values": [{"facetParameter": "locations", "values": [{"descriptor": "Pune", "id": "p", "count": 90}]}]},
        ]

        def item(number, places):
            return {"title": "Engineer", "externalPath": f"/job/Pune/Engineer_R-{number}", "locationsText": places}

        pages = [
            {"total": 500, "facets": facets, "jobPostings": []},
            {"total": 21, "jobPostings": [item(1, "2 Locations"), {}]},
            {"total": 0, "jobPostings": [item(2, "Pune")]},
        ]
        info = {"jobDescription": "<p>Build</p>", "location": "Pune", "additionalLocations": ["Chennai"], "remoteType": "On Site",
                "country": {"descriptor": "India"}, "startDate": "2026-12-30"}  # fmt: skip
        collector = COLLECTORS["workday"](WORKDAY | {"locations": ["India", "Pune"]})
        with patch("integrations.job_sources.workday.get_json", side_effect=[*pages, {"jobPostingInfo": info}, NotFound("gone")]) as get:
            jobs = list(collector.fetch())
            self.assertTrue(collector.complete(jobs[0]))
            self.assertFalse(collector.complete(jobs[1]))
        bodies = [call.kwargs["body"] for call in get.call_args_list[:3]]
        self.assertEqual([(b["appliedFacets"], b["offset"]) for b in bodies], [({}, 0), ({"country": ["in"]}, 0), ({"country": ["in"]}, 20)])
        self.assertEqual(get.call_args_list[3].args[0], "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/Jobs/job/Pune/Engineer_R-1")
        self.assertEqual((jobs[0].external_id, jobs[0].url), ("R-1", "https://acme.wd5.myworkdayjobs.com/Jobs/job/Pune/Engineer_R-1"))
        self.assertEqual((jobs[0].location, jobs[0].work_mode, jobs[0].description), ("Pune; Chennai, India", "onsite", "Build"))
        self.assertEqual(jobs[0].posted_at.day, 30)

    def test_workday_reads_a_sample_of_a_huge_board(self):
        collector = COLLECTORS["workday"](WORKDAY)
        with patch("integrations.job_sources.workday.get_json", return_value={"total": 2000, "jobPostings": []}) as get:
            list(collector.fetch())
        self.assertEqual((get.call_count, collector.is_partial), (10, True))

    def test_oracle(self):
        item = {"Id": "7", "Title": "Engineer", "PostedDate": "2026-12-30", "PrimaryLocation": "Pune, India",
                "WorkplaceTypeCode": "ORA_HYBRID", "secondaryLocations": [{"Name": "Chennai, India"}]}  # fmt: skip
        listing = {"items": [{"TotalJobsCount": 1, "requisitionList": [item]}]}
        detail = {"items": [{"ExternalDescriptionStr": "<p>Build</p>", "ExternalQualificationsStr": "<p>Python</p>"}]}
        collector = COLLECTORS["oracle"](ORACLE | {"country": "IN"})
        with patch("integrations.job_sources.oracle.get_json", side_effect=[listing, detail, {"items": []}]) as get:
            [job] = collector.fetch()
            self.assertTrue(collector.complete(job))
            self.assertFalse(collector.complete(posting(8)))
        self.assertIn("siteNumber=CX_1,limit=200,offset=0,sortBy=POSTING_DATES_DESC,location=India", get.call_args_list[0].args[0])
        self.assertEqual(job.url, "https://acme.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/7")
        self.assertEqual((job.location, job.work_mode), ("Pune, India; Chennai, India", "hybrid"))
        self.assertEqual(job.description, "Build\n\nQualifications\nPython")

    def test_eightfold(self):
        def page(*ids):
            item = {"name": "Engineer", "locations": ["India, Pune"], "postedTs": 1798699379, "workLocationOption": "onsite"}
            return {"data": {"count": 11, "positions": [item | {"id": number} for number in ids]}}

        collector = COLLECTORS["eightfold"](BOARD | {"country": "IN"})
        replies = [page(*range(10)), page(10), {"data": {"jobDescription": "<b>Build</b>"}}, NotFound("gone")]
        patches = patch("integrations.job_sources.eightfold.get_json", side_effect=replies), patch("time.sleep")
        with patches[0] as get, patches[1], patch("integrations.job_sources.eightfold.MAX_JOBS", 11):
            jobs = list(collector.fetch())
            self.assertTrue(collector.complete(jobs[0]))
            self.assertFalse(collector.complete(jobs[1]))
            collector.details_left = 0
            self.assertTrue(collector.complete(jobs[2]))
        self.assertEqual((get.call_count, jobs[2].description), (4, ""))  # Left for the next collection.
        params = get.call_args_list[1].kwargs["params"]
        self.assertEqual((params["domain"], params["location"], params["start"]), ("acme.com", "India", 10))
        self.assertEqual((len(jobs), jobs[0].url), (11, "https://acme.eightfold.ai/careers/job/0"))
        self.assertEqual((jobs[0].work_mode, jobs[0].description, jobs[0].posted_at.year), ("onsite", "Build", 2026))

    def test_rippling(self):
        item = {"uuid": "a", "name": "Engineer", "url": "https://ats.rippling.com/acme/jobs/a", "workLocation": {"label": "Bangalore, India"}}
        detail = {"description": {"company": "<p>Acme</p>", "role": "<p>Build</p>"}, "workLocations": ["Bangalore, India", "Remote (India)"],
                  "createdOn": "2026-12-23T09:12:46.120000-08:00"}  # fmt: skip
        collector = COLLECTORS["rippling"](BOARD)
        with patch("integrations.job_sources.rippling.get_json", side_effect=[[item], detail]):
            [job] = collector.fetch()
            self.assertTrue(collector.complete(job))
        self.assertEqual((job.location, job.work_mode), ("Bangalore, India; Remote (India)", "remote"))
        self.assertEqual((job.description, job.posted_at.day), ("Build\n\nAcme", 23))

    def test_amazon(self):
        item = {"id_icims": "9", "title": "SDE", "job_path": "/en/jobs/9/sde", "normalized_location": "Bengaluru, Karnataka, IND",
                "posted_date": "December  3, 2026", "description": "Build", "basic_qualifications": "- 3+ years<br/>- Java"}  # fmt: skip
        collector = COLLECTORS["amazon"]({"queries": ["software"], "country": "IN"})
        with patch("integrations.job_sources.amazon.get_json", return_value={"hits": 1, "jobs": [item]}) as get:
            [job] = collector.fetch()
        self.assertEqual(get.call_args.kwargs["params"]["normalized_country_code[]"], "IND")
        self.assertEqual((job.company, job.url), ("Amazon", "https://www.amazon.jobs/en/jobs/9/sde"))
        self.assertEqual((job.location, job.posted_at.day), ("Bengaluru, Karnataka, India", 3))
        self.assertEqual(job.description, "Build\n\nBasic qualifications\n- 3+ years\n- Java")
        with self.assertRaisesMessage(SourceError, "cannot search in FR"):
            list(COLLECTORS["amazon"]({"queries": ["software"], "country": "FR"}).fetch())

    def test_career_site_addresses(self):
        good = {"workday": ["acme.wd5/Jobs"], "oracle": ["jpmc.fa/CX_1001", "a.fa.us2/CX"], "eightfold": ["acme"]}
        bad = {"workday": ["acme", "x.example/a", "acme.wd5/a/b"], "oracle": ["acme", "a.fa/b?c", "a.fa@evil/b"], "eightfold": ["a.b", "a/b"]}
        for boards, expected in ((good, True), (bad, False)):
            for key, names in boards.items():
                for name in names:
                    serializer = CONFIG_SERIALIZERS[key](data={"company": "Acme", "board": name})
                    self.assertEqual(serializer.is_valid(), expected, name)
        self.assertFalse(CONFIG_SERIALIZERS["oracle"](data=ORACLE | {"country": "FR"}).is_valid())

    def test_unexpected_format(self):
        for key, config in (("greenhouse", BOARD), ("lever", BOARD), ("ashby", BOARD), ("smartrecruiters", BOARD), ("workday", WORKDAY), ("oracle", ORACLE), ("eightfold", BOARD), ("rippling", BOARD), ("amazon", {"queries": ["a"]}), ("himalayas", {"queries": ["a"]})):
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

    def test_details_are_read_only_for_wanted_jobs(self):
        source = make_source("smartrecruiters", config=BOARD | {"title_keywords": ["engineer"]})
        with patch.object(COLLECTORS["smartrecruiters"], "complete", side_effect=lambda job: job.external_id == "1") as complete:
            collect(source, posting(1), posting(2, title="Accountant"), posting(3))
        self.assertEqual(complete.call_count, 2)
        self.assertEqual(Job.objects.get().external_id, "1")

    def test_known_details_are_not_read_again(self):
        source = make_source("workday", config=WORKDAY)
        listed = {"description": "", "location": "India (2 Locations)"}

        def complete(self, job):
            job.description, job.location = f"About {job.title}", "Pune; Chennai, India"
            return True

        with patch.object(COLLECTORS["workday"], "complete", autospec=True, side_effect=complete) as read:
            collect(source, posting(1, **listed), posting(2, **listed))
            collect(source, posting(1, **listed), posting(2, **listed, title="Data Engineer"))
        self.assertEqual(read.call_count, 3)
        jobs = Job.objects.order_by("external_id").values_list("description", "location")
        self.assertEqual(list(jobs), [("About Backend Engineer", "Pune; Chennai, India"), ("About Data Engineer", "Pune; Chennai, India")])

    def test_partly_read_board_closes_nothing(self):
        source = make_source()
        collect(source, posting(1), posting(2))
        with patch.object(COLLECTORS["lever"], "__init__", lambda self, config: self.__dict__.update(config=config, skipped=0, is_partial=True)):
            collect(source, posting(1))
        self.assertTrue(Job.objects.get(external_id="2").is_active)
        self.assertIsNotNone(Job.objects.get(external_id="1").expires_at)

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
        from apps.jobs.management.commands.add_starter_sources import BOARDS
        from apps.jobs.serializers import CONFIG_SERIALIZERS

        call_command("add_starter_sources", stdout=StringIO())
        call_command("add_starter_sources", stdout=StringIO())
        for source in JobSource.objects.all():
            CONFIG_SERIALIZERS[source.collector](data=source.config).is_valid(raise_exception=True)
        self.assertEqual(JobSource.objects.count(), len(BOARDS) + 2)  # Himalayas and Amazon.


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

    def test_delete_keeps_jobs_in_use(self):
        source = make_source()
        collect(source, posting(1), posting(2))
        used = Job.objects.get(external_id="1")
        Application.objects.create(owner=get_local_user(), job=used)
        url = f"/api/job-sources/{source.pk}/"
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 404)
        job = Job.objects.get()
        self.assertEqual((job.pk, job.source.collector), (used.pk, "manual"))
        self.assertIsNotNone(job.expires_at)
        self.assertEqual(self.client.delete(f"/api/job-sources/{job.source_id}/").status_code, 404)

    def test_collect_and_cooldown(self):
        source = make_source()
        url = f"/api/job-sources/{source.pk}/collect/"
        with patch.object(COLLECTORS["lever"], "fetch", return_value=iter([posting()])):
            response = self.client.post(url)
        self.assertEqual((response.status_code, response.json()["active_jobs"]), (200, 1))
        self.assertEqual(self.client.post(url).status_code, 409)


@override_settings(LOCAL_SINGLE_USER_MODE=True)
class SaveJobTests(APITestCase):
    body = {
        "url": "https://www.linkedin.com/jobs/search/?currentJobId=4123",
        "title": "Python Developer",
        "company": "Acme Pvt Ltd",
        "location": "Pune",
        "description": "3+ years of experience",
    }

    def save(self, **values):
        return self.client.post("/api/jobs/", self.body | values, format="json")

    def test_saved_job_is_listed_tracked_and_has_no_source_to_collect(self):
        response = self.save()
        self.assertEqual((response.status_code, response.json()["created"]), (201, True))
        job = self.client.get(f"/api/jobs/{response.json()['id']}/").json()
        self.assertEqual((job["source"], job["application_status"], job["is_active"]), ("LinkedIn", "saved", True))
        self.assertEqual(job["application_url"], "https://www.linkedin.com/jobs/view/4123")
        self.assertEqual(self.client.get("/api/jobs/").json()["count"], 1)
        self.assertFalse(self.client.get("/api/job-sources/").json()[0]["is_active"])
        source = JobSource.objects.get()
        self.assertEqual(self.client.patch(f"/api/job-sources/{source.pk}/", {"is_active": True}).status_code, 404)

    def test_saving_again_corrects_it_and_keeps_the_status(self):
        first = self.save().json()
        self.client.put(f"/api/jobs/{first['id']}/application/", {"status": "applied"}, format="json")
        again = self.save(url="https://in.linkedin.com/jobs/view/python-developer-4123?trk=x", title="Senior Developer")
        self.assertEqual((again.status_code, again.json()), (200, {"id": first["id"], "created": False}))
        job = self.client.get(f"/api/jobs/{first['id']}/").json()
        self.assertEqual((job["title"], job["application_status"]), ("Senior Developer", "applied"))

    def test_two_saved_jobs_stay_separate(self):
        self.save()
        self.save(url="https://www.linkedin.com/jobs/view/5")
        self.save(url="https://acme.example/careers/5")
        self.assertEqual(Job.objects.count(), 3)
        self.assertEqual(set(JobSource.objects.values_list("name", flat=True)), {"LinkedIn", "Added by you"})

    def test_job_from_a_company_board_is_only_tracked(self):
        collect(make_source(), posting(1))
        response = self.save(url="https://x.example/1", title="Changed")
        job = self.client.get(f"/api/jobs/{response.json()['id']}/").json()
        self.assertEqual((job["title"], job["application_status"], job["source"]), ("Backend Engineer", "saved", "Lever"))

    def test_rejects_bad_input(self):
        for values in ({"url": "javascript:alert(1)"}, {"url": "ftp://x.example/1"}, {"title": ""}, {"company": " "}):
            self.assertEqual(self.save(**values).status_code, 400, values)
        self.assertFalse(Job.objects.exists())
