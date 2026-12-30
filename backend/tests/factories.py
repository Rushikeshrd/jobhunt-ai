"""Records for automated tests only. Never loaded into the application database."""

import hashlib
import itertools

from django.utils import timezone

from apps.jobs.models import Company, Job, JobSource
from apps.resumes.models import Resume

_counter = itertools.count(1)


def make_job(**overrides):
    n = next(_counter)
    url = f"https://jobs.example.com/{n}"
    values = {
        "company": Company.objects.create(name=f"Company {n}", normalized_name=f"company {n}"),
        "source": JobSource.objects.get_or_create(slug="test", defaults={"name": "Test", "collector": "lever"})[0],
        "external_id": str(n),
        "title": "Backend Developer",
        "application_url": url,
        "url_hash": hashlib.sha256(url.encode()).hexdigest(),
        "last_collected_at": timezone.now(),
    }
    return Job.objects.create(**(values | overrides))


def make_resume(owner, **overrides):
    n = next(_counter)
    values = {
        "title": f"Resume {n}",
        "file": f"resumes/original/{n}.pdf",
        "original_filename": "cv.pdf",
        "file_type": "pdf",
        "file_size": 100,
        "file_sha256": hashlib.sha256(str(n).encode()).hexdigest(),
    }
    return Resume.objects.create(owner=owner, **(values | overrides))
