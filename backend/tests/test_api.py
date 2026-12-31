from datetime import timedelta
from unittest.mock import patch

from django.db import OperationalError
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.applications.models import Application
from apps.matching.models import JobMatch
from apps.profiles.models import User
from apps.profiles.services import get_local_user

from .factories import make_job, make_resume


class HealthTests(APITestCase):
    def test_reports_connected_database(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "connected"})

    def test_reports_unavailable_database(self):
        with patch("apps.common.views.connection.cursor", side_effect=OperationalError("down")):
            response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["database"], "unavailable")


@override_settings(LOCAL_SINGLE_USER_MODE=True, TRUSTED_ORIGINS=["http://localhost:5173"])
class ProfileTests(APITestCase):
    url = "/api/profile/"

    def patch_profile(self, data, **extra):
        return self.client.patch(self.url, data, format="json", **extra)

    def test_creates_one_local_user(self):
        self.client.get(self.url)
        self.client.get(self.url)
        user = User.objects.get()
        self.assertFalse(user.has_usable_password())

    def test_saves_and_normalizes(self):
        response = self.patch_profile(
            {
                "profile": {"full_name": "Test User", "skills": ["Python", " python ", "Django"]},
                "preferences": {"work_modes": ["remote"], "min_salary": 10, "max_salary": 20},
            }
        )
        self.assertEqual(response.status_code, 200)
        saved = self.client.get(self.url).json()
        self.assertEqual(saved["profile"]["skills"], ["Python", "Django"])
        self.assertEqual(saved["preferences"]["work_modes"], ["remote"])

    def test_invalid_section_saves_nothing(self):
        response = self.patch_profile(
            {"profile": {"full_name": "Changed"}, "preferences": {"min_salary": 20, "max_salary": 10}}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("max_salary", response.json()["error"]["details"]["preferences"])
        self.assertEqual(self.client.get(self.url).json()["profile"]["full_name"], "")

    def test_salary_range_checked_against_saved_value(self):
        self.patch_profile({"preferences": {"min_salary": 20}})
        self.assertEqual(self.patch_profile({"preferences": {"max_salary": 10}}).status_code, 400)

    def test_rejects_non_object_bodies(self):
        self.assertEqual(self.patch_profile([1]).status_code, 400)
        self.assertEqual(self.patch_profile({"profile": "text"}).status_code, 400)

    def test_untrusted_origin_cannot_write(self):
        body = {"profile": {"full_name": "Attacker"}}
        self.assertEqual(self.patch_profile(body, HTTP_ORIGIN="https://evil.example").status_code, 403)
        self.assertEqual(self.patch_profile(body, HTTP_ORIGIN="http://localhost:5173").status_code, 200)

    @override_settings(LOCAL_SINGLE_USER_MODE=False)
    def test_denied_when_single_user_mode_is_off(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertFalse(User.objects.exists())


@override_settings(LOCAL_SINGLE_USER_MODE=True, RELEVANT_MATCH_THRESHOLD=60)
class DashboardTests(APITestCase):
    def summary(self):
        return self.client.get("/api/dashboard/summary/").json()

    def test_empty(self):
        data = self.summary()
        self.assertEqual({v for k, v in data.items() if k != "relevant_threshold"}, {0})

    def test_counts_only_current_user(self):
        user = get_local_user()
        other = User.objects.create(username="other")
        saved, interviewing, inactive = make_job(), make_job(), make_job(is_active=False)
        old = make_job(posted_at=timezone.now() - timedelta(days=200))
        Application.objects.create(owner=user, job=saved)
        Application.objects.create(owner=user, job=interviewing, status="interview", applied_at=timezone.now())
        Application.objects.create(owner=other, job=saved)
        for owner, job, score in [(user, saved, 60), (user, interviewing, 59), (user, inactive, 90), (user, old, 90), (other, saved, 95)]:
            JobMatch.objects.create(owner=owner, job=job, resume=make_resume(owner), score=score, is_recommended=True)

        data = self.summary()
        self.assertEqual(data["total_jobs"], 3)
        self.assertEqual(data["relevant_jobs"], 1)
        self.assertEqual(data["saved_jobs"], 1)
        self.assertEqual(data["applications_submitted"], 1)
