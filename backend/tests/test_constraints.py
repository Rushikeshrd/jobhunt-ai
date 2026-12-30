from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.applications.models import Application
from apps.contacts.models import Contact
from apps.matching.models import JobMatch
from apps.outreach.models import OutreachEmail
from apps.profiles.models import User
from apps.resumes.models import TailoredResumeVersion

from .factories import make_job, make_resume


class ConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="owner")
        self.job = make_job()

    def assertRejected(self, constraint, create):
        with self.assertRaisesRegex(IntegrityError, constraint), transaction.atomic():
            create()

    def test_job_url_and_external_id_are_unique(self):
        self.assertRejected("url_hash", lambda: make_job(url_hash=self.job.url_hash))
        self.assertRejected("job_unique_external_id", lambda: make_job(external_id=self.job.external_id))
        make_job(external_id="")
        make_job(external_id="")

    def test_one_application_per_job(self):
        def create():
            return Application.objects.create(owner=self.user, job=self.job)

        create()
        self.assertRejected("application_unique_job", create)

    def test_one_recommended_resume_per_job(self):
        def create():
            return JobMatch.objects.create(
                owner=self.user, job=self.job, resume=make_resume(self.user), score=50, is_recommended=True
            )

        create()
        self.assertRejected("match_one_recommended", create)

    def test_same_file_uploaded_once_per_owner(self):
        first = make_resume(self.user)
        self.assertRejected(
            "resume_unique_file", lambda: make_resume(self.user, file_sha256=first.file_sha256)
        )
        make_resume(User.objects.create(username="other"), file_sha256=first.file_sha256)

    def test_verified_contact_needs_email(self):
        self.assertRejected(
            "contact_sendable_requires_email",
            lambda: Contact.objects.create(
                owner=self.user,
                company=self.job.company,
                contact_type="hr",
                verification_status="verified",
                discovered_at=timezone.now(),
            ),
        )

    def test_email_cannot_be_sent_without_approval(self):
        for status in ("sending", "sent"):
            self.assertRejected(
                "outreach_send_requires_approval",
                lambda status=status: OutreachEmail.objects.create(
                    owner=self.user,
                    job=self.job,
                    kind="hr",
                    recipient_email="hr@example.com",
                    subject="s",
                    body="b",
                    status=status,
                    sent_at=timezone.now(),
                ),
            )

    def test_deleting_original_keeps_tailored_version(self):
        resume = make_resume(self.user)
        version = TailoredResumeVersion.objects.create(
            owner=self.user, job=self.job, source_resume=resume, source_snapshot={}, content={}, version_number=1
        )
        resume.delete()
        version.refresh_from_db()
        self.assertIsNone(version.source_resume)
