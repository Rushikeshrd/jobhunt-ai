import copy
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pymupdf
import requests
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.matching.engine import JobFacts
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from apps.resumes.models import TailoredResumeVersion
from apps.resumes.parsing.extract import extract
from apps.resumes.parsing.parser import empty_resume, parse_resume
from apps.resumes.tailoring.builder import find_locked_changes, find_warnings, improve_wording, reorder
from apps.resumes.tailoring.documents import render_docx, render_pdf
from apps.matching.models import JobMatch
from apps.matching.services import refresh_matches
from apps.resumes.tailoring.facts import check_rewrite, find_unsupported
from integrations.ai.base import AIError
from integrations.ai.groq import GroqProvider

from .factories import make_job, make_resume

SOURCE = empty_resume() | {
    "contact": {
        "name": "Asha Example",
        "email": "asha@example.com",
        "phone": "+91 98765 43210",
        "location": "",
        "links": ["https://github.com/asha"],
    },
    "summary": "Backend developer with 3 years of experience in Python and Django.",
    "skills": ["Git", "Python", "Django", "Kafka"],
    "experience": [
        {
            "title": "Software Engineer",
            "company": "Acme Systems",
            "location": "Pune",
            "start_date": "Jan 2022",
            "end_date": "Present",
            "description": [
                "Wrote internal documentation",
                "Built REST APIs in Django, cutting response time by 18%",
                "Stack: Python, Django",
            ],
        }
    ],
    "projects": [
        {"name": "Blog", "link": "", "technologies": ["HTML"], "description": ["Made a static site"]},
        {"name": "Queue", "link": "", "technologies": ["Python", "Kafka"], "description": ["Processed event streams"]},
    ],
    "education": [
        {
            "degree": "B.Tech in Computer Science",
            "institution": "Example University",
            "start_date": "2017",
            "end_date": "2021",
            "details": [],
        }
    ],
    "certifications": ["AWS Cloud Practitioner"],
}
JOB = JobFacts("Django Developer", description="Kafka and Python.\nKubernetes needed.")
BULLET = SOURCE["experience"][0]["description"][1]


class FactCheckTests(SimpleTestCase):
    def test_accepts_honest_rewording(self):
        for text in (
            "Developed REST APIs in Django that cut response time by 18%",
            "Reduced response time by 18% by building Django REST APIs.",
            "Built Python-based REST APIs in Django, reducing response time by 18%",  # Django implies Python.
        ):
            self.assertEqual(check_rewrite(text, BULLET), [], text)

    def test_rejects_added_or_lost_facts(self):
        for text, reason in {
            "Built REST APIs in Django, cutting response time by 38%": "number 38",
            "Built REST APIs in Django, cutting response time": "drops the figure 18",
            "Built REST APIs in Django and Kafka, cutting response time by 18%": "adds Kafka",
            "Led a team building REST APIs in Django, cutting response time by 18%": "claim",
            "Built REST APIs in Django for Globex, cutting response time by 18%": "name Globex",
            "Built three REST APIs in Django, cutting response time by 18%": "number 3",
            "Built REST APIs in Django using HATEOAS, cutting response time by 18%": "name HATEOAS",
            BULLET + " while collaborating closely with many different teams across the whole organisation": "longer",
        }.items():
            self.assertIn(reason, "; ".join(check_rewrite(text, BULLET)), text)

    def test_numbers_must_measure_the_same_thing(self):
        source = "Built 10 services in 2 years, cutting load by 40%"
        for text in ("10 years of experience", "Built 10+ services", "Cut load 2%", "Ran 40 services"):
            self.assertIn("adds the number", "; ".join(find_unsupported(text, source)), text)
        self.assertIn("adds the number 3 years", find_unsupported("Three years of experience", source))
        for text in ("Cut load by 40 percent", "Built ten services", "In 2 years", "In two years"):
            self.assertEqual(find_unsupported(text, source), [], text)

    def test_allowed_skills(self):
        self.assertEqual(find_unsupported("Uses Kafka", "Uses Python", {"Kafka"}), [])


class BuilderTests(SimpleTestCase):
    def improve(self, summary=SOURCE["summary"], rewrites=()):
        provider = Mock()
        provider.generate_json.return_value = {
            "summary": summary,
            "rewrites": [{"id": slot, "text": text} for slot, text in rewrites],
        }
        content, changes = improve_wording(SOURCE, SOURCE, JOB, provider)
        return content, changes, provider.generate_json.call_args.kwargs["user"]

    def test_reorder_changes_order_only(self):
        content = reorder(SOURCE, JOB)
        self.assertEqual(content["skills"], ["Django", "Python", "Kafka", "Git"])
        self.assertEqual([p["name"] for p in content["projects"]], ["Queue", "Blog"])
        lines = content["experience"][0]["description"]
        self.assertEqual((lines[0], lines[-1]), (BULLET, "Stack: Python, Django"))
        self.assertCountEqual(lines, SOURCE["experience"][0]["description"])
        self.assertEqual(find_locked_changes(content, SOURCE), {})
        self.assertEqual(find_warnings(content, SOURCE), [])

    def test_applies_good_and_rejects_bad_suggestions(self):
        good = "Developed Django REST APIs, cutting response time by 18%"
        content, changes, _ = self.improve(
            summary="Python and Django backend developer with 5 years of experience.",
            rewrites=[("e0.1", good), ("p0.0", "Made a static site for Google"), ("e9.9", "x"), ("e0.2", "Stack: Go")],
        )
        self.assertEqual(content["experience"][0]["description"][1], good)
        self.assertEqual(content["summary"], SOURCE["summary"])
        self.assertEqual(content["projects"], SOURCE["projects"])
        self.assertEqual([c["applied"] for c in changes], [False, True, False])
        self.assertIn("number 5", changes[0]["reason"])

    def test_contact_details_are_not_sent(self):
        source = copy.deepcopy(SOURCE)
        source["experience"][0]["description"].append("Contact asha@example.com for references")
        provider = Mock()
        provider.generate_json.return_value = {"summary": "", "rewrites": []}
        improve_wording(source, source, JOB, provider)
        sent = str(provider.generate_json.call_args)
        for private in ("Asha", "asha@example.com", "98765", "github.com/asha"):
            self.assertNotIn(private, sent)
        self.assertIn(BULLET, sent)

    def test_locked_facts(self):
        for section, field in (("experience", "company"), ("experience", "end_date"), ("education", "degree")):
            content = copy.deepcopy(SOURCE)
            content[section][0][field] = "Changed"
            self.assertIn(section, find_locked_changes(content, SOURCE))
        hidden = copy.deepcopy(SOURCE)
        hidden["projects"].pop()
        self.assertEqual(find_locked_changes(hidden, SOURCE), {})
        hidden["experience"] *= 2
        self.assertIn("experience", find_locked_changes(hidden, SOURCE))

    def test_warns_about_unsupported_edits(self):
        content = copy.deepcopy(SOURCE)
        content["skills"].append("Kubernetes")
        content["experience"][0]["description"][0] = "Saved $5000"
        self.assertEqual(len(find_warnings(content, SOURCE)), 2)
        self.assertEqual(len(find_warnings(content, SOURCE, ["Kubernetes"])), 1)


class DocumentTests(SimpleTestCase):
    def test_documents_can_be_read_back(self):
        data = copy.deepcopy(SOURCE)
        data["summary"] = "Efficient workflow & <certified> office work, “naïve” ₹ 5 – ok."
        for kind, render in (("docx", render_docx), ("pdf", render_pdf)):
            text = extract(render(data), kind)
            parsed = parse_resume(text)
            for field in ("contact", "summary", "skills", "experience", "certifications"):
                expected = data[field]
                if field == "contact":
                    parsed[field]["links"], expected = [], expected | {"links": []}
                self.assertEqual(parsed[field], expected, (kind, field))
            self.assertIn("https://github.com/asha", text.links)

    def test_pdf_text_has_no_joined_letters(self):
        with pymupdf.open(stream=render_pdf(SOURCE | {"summary": "Efficient workflow offices fjord"}), filetype="pdf") as pdf:
            text = pdf[0].get_text()
        self.assertIn("Efficient workflow offices", text)
        self.assertIn("Certifications", text)

    def test_minimal_resume(self):
        self.assertTrue(render_docx(empty_resume()))
        self.assertTrue(render_pdf(empty_resume() | {"summary": "x"}))


class GroqTests(SimpleTestCase):
    def call(self, status=200, content='{"a": 1}', finish="stop", headers=None, raw=None):
        response = requests.Response()
        response.status_code = status
        response.headers.update(headers or {})
        body = {"choices": [{"finish_reason": finish, "message": {"content": content}}]}
        response._content = raw if raw is not None else json.dumps(body).encode()
        with patch("integrations.ai.groq.requests.post", return_value=response) as self.post:
            return GroqProvider("secret-key", "openai/gpt-oss-120b").generate_json(
                system="s", user="u", schema={}, max_tokens=10
            )

    def test_request_and_answer(self):
        self.assertEqual(self.call(), {"a": 1})
        body = self.post.call_args.kwargs["json"]
        self.assertTrue(body["response_format"]["json_schema"]["strict"])

    def test_errors(self):
        for options, message in [
            ({"status": 401, "raw": b"{}"}, "rejected the API key"),
            ({"status": 429, "headers": {"retry-after": "12"}}, "in 12 seconds"),
            ({"status": 500, "raw": b"oops"}, "HTTP 500"),
            ({"finish": "length"}, "cut off"),
            ({"content": "not json"}, "unexpected"),
            ({"content": "[]"}, "unexpected"),
        ]:
            with self.assertRaisesMessage(AIError, message) as caught:
                self.call(**options)
            self.assertNotIn("secret-key", str(caught.exception))
        with patch("integrations.ai.groq.requests.post", side_effect=requests.Timeout):
            with self.assertRaisesMessage(AIError, "too long"):
                GroqProvider("k", "m").generate_json(system="", user="", schema={}, max_tokens=1)


NO_KEY = {"groq": {"api_key": "", "model": "m"}}


class TailoringApiTests(APITestCase):
    url = "/api/tailored-resumes/"

    def setUp(self):
        self.media = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        overrides = override_settings(MEDIA_ROOT=self.media, LOCAL_SINGLE_USER_MODE=True, AI_PROVIDERS=NO_KEY)
        overrides.enable()
        self.addCleanup(overrides.disable)
        self.user = get_local_user()
        self.job = make_job(title="Django Developer", description="Kafka, Kubernetes")
        self.resume = make_resume(self.user, parsed_data=SOURCE, reviewed_at=timezone.now(), title="Main CV")

    def create(self, use_ai=False):
        body = {"job": str(self.job.pk), "resume": str(self.resume.pk), "use_ai": use_ai}
        return self.client.post(self.url, body, format="json")

    def finalize(self, version_id, confirmed=True):
        return self.client.post(f"{self.url}{version_id}/finalize/", {"confirmed": confirmed}, format="json")

    def files(self):
        return [p for p in self.media.rglob("*") if p.is_file()]

    def test_full_workflow_with_history(self):
        Application.objects.create(owner=self.user, job=self.job)
        response = self.create()
        self.assertEqual(response.status_code, 201, response.content)
        draft = response.json()
        self.assertEqual((draft["version_number"], draft["status"], draft["warnings"]), (1, "draft", []))
        self.assertEqual(draft["match"]["missing_skills"], ["Kubernetes"])
        url = f"{self.url}{draft['id']}/"
        self.assertEqual(self.client.get(f"{url}file/pdf/").status_code, 404)

        content = draft["content"] | {"summary": "Django developer."}
        self.assertEqual(self.client.patch(url, {"content": content}, format="json").status_code, 200)
        self.assertEqual(self.finalize(draft["id"], confirmed=False).status_code, 400)
        self.assertEqual(self.finalize(draft["id"]).json()["status"], "final")
        self.assertEqual(self.client.patch(url, {"content": content}, format="json").status_code, 400)
        self.assertEqual(self.finalize(draft["id"]).status_code, 400)
        self.assertEqual(len(self.files()), 2)
        self.assertEqual(str(Application.objects.get().tailored_resume_id), draft["id"])

        for kind, start in (("docx", b"PK"), ("pdf", b"%PDF")):
            download = self.client.get(f"{url}file/{kind}/")
            self.assertTrue(b"".join(download.streaming_content).startswith(start))
            self.assertIn(f"Asha_Example_Company_{''}", download["Content-Disposition"])
        self.assertEqual(self.client.get(f"{url}file/exe/").status_code, 404)

        copied = self.client.post(f"{url}copy/").json()
        self.assertEqual((copied["version_number"], copied["status"]), (2, "draft"))
        self.assertEqual(copied["content"]["summary"], "Django developer.")
        self.assertEqual(len(self.client.get(self.url, {"job": str(self.job.pk)}).json()), 2)
        self.resume.refresh_from_db()
        self.assertEqual(self.resume.parsed_data, SOURCE)

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.files(), [])

    def test_score_follows_the_tailored_text(self):
        refresh_matches(self.user)
        draft = self.create().json()
        original = float(JobMatch.objects.get(resume=self.resume).score)
        self.assertEqual(draft["match"]["original_score"], original)
        content = draft["content"] | {"skills": [*draft["content"]["skills"], "Kubernetes"]}
        saved = self.client.patch(f"{self.url}{draft['id']}/", {"content": content}, format="json").json()
        self.assertGreater(saved["match"]["score"], draft["match"]["score"])
        self.assertEqual(saved["match"]["original_score"], original)
        listed = self.client.get(self.url).json()[0]
        self.assertEqual(listed["match"], saved["match"])

    def test_finishing_later_does_not_change_the_resume_applied_with(self):
        first, second = self.create().json(), self.create().json()
        application = Application.objects.create(owner=self.user, job=self.job)
        self.finalize(first["id"])
        Application.objects.update(applied_at=timezone.now())
        self.finalize(second["id"])
        application.refresh_from_db()
        self.assertEqual(str(application.tailored_resume_id), first["id"])

    def test_cannot_change_locked_facts(self):
        draft = self.create().json()
        draft["content"]["experience"][0]["company"] = "Google"
        response = self.client.patch(f"{self.url}{draft['id']}/", {"content": draft["content"]}, format="json")
        self.assertIn("experience", response.json()["error"]["details"]["content"])

    def test_ai_not_set_up_or_failing_saves_nothing(self):
        self.assertFalse(self.client.get("/api/ai/status/").json()["available"])
        self.assertIn("GROQ_API_KEY", self.create(use_ai=True).json()["error"]["message"])
        with (
            override_settings(AI_PROVIDERS={"groq": {"api_key": "k", "model": "m"}}),
            patch.object(GroqProvider, "generate_json", side_effect=AIError("Limit reached")),
        ):
            response = self.create(use_ai=True)
        self.assertEqual((response.status_code, response.json()["error"]["message"]), (502, "Limit reached"))
        self.assertFalse(TailoredResumeVersion.objects.exists())

    def test_ai_changes_are_recorded(self):
        answer = {"summary": "Django and Python backend developer with 3 years of experience.", "rewrites": []}
        with (
            override_settings(AI_PROVIDERS={"groq": {"api_key": "top-secret", "model": "m"}}),
            patch.object(GroqProvider, "generate_json", return_value=answer),
        ):
            status = self.client.get("/api/ai/status/")
            draft = self.create(use_ai=True).json()
        self.assertNotIn("top-secret", status.content.decode())
        self.assertEqual((draft["content"]["summary"], draft["generated_by"]), (answer["summary"], "Groq m"))
        self.assertTrue(draft["change_summary"][0]["applied"])

    def test_requires_reviewed_resume_and_hides_other_users(self):
        draft = self.create().json()
        TailoredResumeVersion.objects.update(owner=User.objects.create(username="other"))
        self.assertEqual(self.client.get(self.url).json(), [])
        for path in ("", "file/pdf/"):
            self.assertEqual(self.client.get(f"{self.url}{draft['id']}/{path}").status_code, 404)
        self.resume.reviewed_at = None
        self.resume.save()
        self.assertEqual(self.create().status_code, 400)
