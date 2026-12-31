from datetime import timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.matching.engine import DEFAULT_WEIGHTS, JobFacts, read_candidate, score_match, score_role, score_skills
from apps.matching.models import JobMatch
from apps.matching.services import refresh_matches
from apps.matching.skills import canonical_skills, is_specific_term, skills_in_text
from apps.profiles.models import User
from apps.profiles.services import get_local_user
from apps.resumes.parsing.parser import empty_resume
from integrations.job_sources import COLLECTORS

from .factories import make_job, make_resume


class SkillTests(SimpleTestCase):
    def test_recognizes_spellings(self):
        cases = {
            "ReactJS and React Native": {"React", "React Native"},
            "We react quickly, spring into action and go to market": set(),
            "Go to market. Experience with Go, Rust": {"Go", "Rust"},
            "Java and JavaScript": {"Java", "JavaScript"},
            "MySQL or NoSQL": {"MySQL", "NoSQL"},
            "C++, C#, ASP.NET": {"C++", "C#", ".NET"},
            "RESTful services; the rest of the team": {"REST APIs"},
            "CI/CD with GitHub Actions": {"CI/CD", "GitHub Actions"},
            "HTML5/CSS3": {"HTML", "CSS"},
        }
        for text, expected in cases.items():
            self.assertEqual(skills_in_text(text), expected, text)

    def test_skill_list_items(self):
        self.assertEqual(canonical_skills("Java 17"), {"Java"})
        self.assertEqual(canonical_skills("spring boot"), {"Spring Boot"})
        self.assertEqual(canonical_skills("go"), {"Go"})
        self.assertEqual(canonical_skills("Design"), set())

    def test_ordinary_words_are_not_custom_terms(self):
        self.assertFalse(is_specific_term("Design"))
        self.assertTrue(is_specific_term("Apache Pulsar"))


def resume_data(skills=(), **sections):
    return empty_resume() | {"skills": list(skills)} | sections


def candidate(skills=("Python", "Django"), **preferences):
    return read_candidate(resume_data(skills), **({"roles": ["Backend Developer"], "years": 3} | preferences))


class RequirementTests(SimpleTestCase):
    def read(self, description, title="Engineer"):
        return JobFacts(title, description=description).requirements

    def test_alternatives_count_once(self):
        self.assertEqual(self.read("Python, Java or Go"), {frozenset({"Python", "Java", "Go"}): 1})
        self.assertEqual(self.read("one of Python, Java"), {frozenset({"Python", "Java"}): 1})
        self.assertEqual(set(self.read("Python, Docker and AWS")), {frozenset({s}) for s in ("Python", "Docker", "AWS")})

    def test_single_requirement_replaces_alternative(self):
        self.assertEqual(set(self.read("Python or Java\n• Strong Python skills")), {frozenset({"Python"})})

    def test_optional_and_title_weights(self):
        found = self.read("Must know Docker\nNice to have\n• Kafka\nRequirements\n• Redis", title="Python Engineer")
        weights = {next(iter(group)): weight for group, weight in found.items()}
        self.assertEqual(weights, {"Python": 3, "Docker": 1, "Kafka": 0.5, "Redis": 1})


class ScoreTests(SimpleTestCase):
    def test_skills(self):
        person = candidate(["Django", "PostgreSQL"], profile_skills=["Celery"])
        result = score_skills(JobFacts("Engineer", description="Python, SQL, Celery, Kafka"), person)
        self.assertEqual(set(result.matching), {"Python", "SQL"})  # Known through Django and PostgreSQL.
        self.assertEqual((result.profile_only, result.missing), (["Celery"], ["Kafka"]))

    def test_unmet_alternatives_are_not_missing(self):
        result = score_skills(JobFacts("Engineer", description="Python, Java or Go"), candidate())
        self.assertEqual((result.matching, result.missing), (["Python"], []))

    def test_role(self):
        titles = ["Backend Developer", "Full Stack Engineer", "Backend and Android Engineer", "Android Developer"]
        values = [score_role(JobFacts(title), candidate())[0] for title in titles]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(len(set(values)), 4)

    def test_experience(self):
        def value(low, high=None, title="Engineer", years=3):
            job = JobFacts(title, experience_min=low, experience_max=high)
            return score_match(job, candidate(years=years)).breakdown["experience"]["score"]

        self.assertEqual([value(2, 4), value(5), value(10), value(0, 1), value(None)], [100, 40, 0, 70, 50])
        self.assertEqual(value(None, title="Senior Engineer"), 40)
        self.assertEqual(value(5, years=None), 50)

    def test_location(self):
        def value(location, mode=""):
            person = candidate(locations=["Bangalore"], work_modes=["remote", "onsite"])
            return score_match(JobFacts("X", location, mode), person).breakdown["location"]["score"]

        self.assertEqual(value("Bengaluru, India", "onsite"), 100)
        self.assertEqual(value("Remote, India", "remote"), 100)
        self.assertEqual(value("Bengaluru", "hybrid"), 40)
        self.assertEqual(value("Pune, India"), 20)

    def test_education(self):
        person = read_candidate(resume_data(education=[{"degree": "B.Tech in CS"}]))
        for text, expected in {
            "Bachelor's or Master's degree": 100,
            "Master’s degree required": 40,
            "Must be a team player who will master tools": 100,
        }.items():
            breakdown = score_match(JobFacts("X", description=text), person).breakdown
            self.assertEqual(breakdown["education"]["score"], expected, text)

    def test_weights_change_the_score(self):
        job = JobFacts("Android Developer", description="Python")
        only = {name: 0 for name in DEFAULT_WEIGHTS}
        self.assertEqual(score_match(job, candidate(), only | {"role": 100}).score, 15)
        self.assertEqual(score_match(job, candidate(), only | {"education": 100}).score, 100)

    def test_empty_inputs(self):
        result = score_match(JobFacts(""), read_candidate(empty_resume()))
        self.assertTrue(0 <= result.score <= 100)


@override_settings(LOCAL_SINGLE_USER_MODE=True)
class MatchApiTests(APITestCase):
    def setUp(self):
        self.user = get_local_user()
        self.client.patch(
            "/api/profile/",
            {"profile": {"total_experience_years": 3}, "preferences": {"preferred_roles": ["Backend Developer"]}},
            format="json",
        )

    def add_resume(self, *skills, **values):
        resume = make_resume(self.user, parsed_data=resume_data(skills), **values)
        return resume

    def review(self, resume):
        body = {"parsed_data": resume.parsed_data}
        self.assertEqual(self.client.patch(f"/api/resumes/{resume.pk}/", body, format="json").status_code, 200)

    def jobs(self, **params):
        response = self.client.get("/api/jobs/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["results"]

    def test_recommends_best_resume_and_only_uses_reviewed(self):
        job = make_job(title="Java Developer", description="Java, Spring Boot")
        python, java = self.add_resume("Python"), self.add_resume("Java", "Spring Boot")
        self.review(python)
        self.assertEqual(self.jobs()[0]["match"]["resume"]["id"], str(python.pk))
        self.review(java)
        self.assertEqual(self.jobs()[0]["match"]["resume"]["id"], str(java.pk))
        detail = self.client.get(f"/api/jobs/{job.pk}/").json()
        self.assertEqual([m["is_recommended"] for m in detail["matches"]], [True, False])
        self.assertEqual(detail["matches"][0]["score_breakdown"]["skills"]["weight"], 40)

    def test_recalculates_when_things_change(self):
        make_job(description="Python, Kafka")
        resume = self.add_resume("Python")
        self.review(resume)
        before = self.jobs()[0]["match"]["score"]
        self.client.patch("/api/profile/", {"profile": {"skills": ["Kafka"]}}, format="json")
        match = self.jobs()[0]["match"]
        self.assertGreater(match["score"], before)
        self.assertEqual(match["profile_only_skills"], ["Kafka"])
        self.client.delete(f"/api/resumes/{resume.pk}/")
        self.assertIsNone(self.jobs()[0]["match"])

    def test_collection_matches_new_jobs(self):
        from .test_job_collection import collect, make_source, posting

        self.review(self.add_resume("Python"))
        collect(make_source(), posting(description="Python"))
        self.assertEqual(self.jobs()[0]["match"]["matching_skills"], ["Python"])
        self.assertIn("lever", COLLECTORS)

    def test_matching_failure_does_not_lose_the_save(self):
        resume = self.add_resume("Python")
        with patch("apps.matching.services.score_match", side_effect=RuntimeError):
            make_job()
            self.review(resume)
        resume.refresh_from_db()
        self.assertIsNotNone(resume.reviewed_at)

    def test_weights(self):
        def save(weights):
            return self.client.patch("/api/profile/", {"preferences": {"matching_weights": weights}}, format="json")

        self.assertEqual(self.client.get("/api/profile/").json()["preferences"]["matching_weights"], DEFAULT_WEIGHTS)
        self.assertEqual(save(DEFAULT_WEIGHTS | {"skills": 30, "role": 30}).status_code, 200)
        for bad in (DEFAULT_WEIGHTS | {"skills": 50}, {"skills": 100}, DEFAULT_WEIGHTS | {"skills": "40"}, [1]):
            self.assertEqual(save(bad).status_code, 400, bad)

    def test_filters_and_sorting(self):
        self.review(self.add_resume("Python"))
        make_job(title="Python Backend Developer", location="Bengaluru", work_mode="onsite", description="Python")
        make_job(title="Android Developer", location="Pune", work_mode="remote", experience_min_years=8)
        refresh_matches(self.user)
        self.assertEqual([j["title"] for j in self.jobs()], ["Python Backend Developer", "Android Developer"])
        for params, expected in [
            ({"role": "android"}, 1),
            ({"location": "bangalore"}, 1),
            ({"work_mode": "remote"}, 1),
            ({"max_experience": 5}, 1),
            ({"min_score": 60}, 1),
            ({"company": "company"}, 2),
            ({"status": "none"}, 2),
            ({"status": "saved"}, 0),
            ({"role": "", "min_score": "", "sort": "company"}, 2),
            ({"sort": "latest"}, 2),
        ]:
            self.assertEqual(len(self.jobs(**params)), expected, params)
        self.assertEqual(self.client.get("/api/jobs/?sort=bad").status_code, 400)

    def test_posted_within(self):
        now = timezone.now()
        make_job(title="New", posted_at=now - timedelta(days=5))
        make_job(title="Old", posted_at=now - timedelta(days=200))
        make_job(title="No date")
        self.assertEqual({j["title"] for j in self.jobs(posted_within=30)}, {"New", "No date"})
        self.assertEqual(len(self.jobs()), 3)
        self.assertEqual(self.client.get("/api/jobs/?posted_within=any").status_code, 400)

    def test_other_users_data_is_hidden(self):
        job, other = make_job(), User.objects.create(username="other")
        JobMatch.objects.create(owner=other, job=job, resume=make_resume(other), score=99, is_recommended=True)
        Application.objects.create(owner=other, job=job)
        (row,) = self.jobs()
        self.assertEqual((row["match"], row["application_status"]), (None, None))

    def test_application_status(self):
        job = make_job()
        url = f"/api/jobs/{job.pk}/application/"
        self.client.put(url, {"status": "saved"}, format="json")
        self.assertEqual(self.jobs(status="saved")[0]["application_status"], "saved")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.client.put(url, {"status": "applied"}, format="json")
        self.client.put(url, {"status": "rejected"}, format="json")
        self.assertIsNotNone(Application.objects.get().applied_at)
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.client.put(url, {"status": "x"}, format="json").status_code, 400)
