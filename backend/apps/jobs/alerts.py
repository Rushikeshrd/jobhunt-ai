"""Adds the jobs from LinkedIn's job alert emails in the user's connected Gmail."""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.matching.services import try_refresh_matches
from apps.outreach import gmail
from integrations.gmail import GmailAuthError, GmailError
from integrations.gmail.job_alerts import SENDER, read_alert
from integrations.job_sources.base import JobPosting

from .models import Job
from .normalize import url_hash
from .services import KEEP_SAVED_JOB, manual_source, store_posting

logger = logging.getLogger(__name__)

DAYS = 14
MAX_EMAILS = 40


def import_alerts(user):
    """Read recent alerts and store jobs that are new. Emails themselves are never stored."""
    client, account, token = gmail.get_access(user)
    if not account.can_read:
        raise GmailError("Reading job alerts is not allowed yet. Allow it in Settings, under Gmail.")
    found, emails, unreadable = {}, 0, 0
    try:
        for message_id in client.search(token, f"from:{SENDER} newer_than:{DAYS}d", MAX_EMAILS):
            emails += 1
            jobs = read_alert(client.read(token, message_id))
            unreadable += not jobs
            for job in jobs:
                found.setdefault(url_hash(job.url), job)
    except GmailAuthError:
        gmail.mark_expired(account)
        raise

    created = []
    # A known job is left alone, so a description the user added is never lost.
    known = set(Job.objects.filter(url_hash__in=found).values_list("url_hash", flat=True))
    for hashed, job in found.items():
        if hashed in known:
            continue
        try:
            with transaction.atomic():
                if _store(hashed, job) == "created":
                    created.append(hashed)
        except Exception:
            logger.exception("Could not store a job from an alert email")
    if created:
        try_refresh_matches(user, Job.objects.filter(url_hash__in=created))
    return {"emails": emails, "found": len(found), "created": len(created), "unreadable": unreadable}


def _store(hashed, job):
    now = timezone.now()
    posting = JobPosting(
        external_id=hashed,
        title=job.title,
        company=job.company,
        url=job.url,
        location=job.location,
        work_mode=job.work_mode,
        expires_at=now + KEEP_SAVED_JOB,
    )
    # Not direct: when the company's own board already has the job, that one is kept.
    return store_posting(manual_source("linkedin.com"), posting, now, is_direct=False)
