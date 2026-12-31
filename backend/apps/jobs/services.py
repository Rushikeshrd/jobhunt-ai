import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.applications.models import Application
from apps.applications.services import set_status
from apps.matching.services import match_collected_jobs, try_refresh_matches
from integrations.job_sources import COLLECTORS
from integrations.job_sources.base import JobPosting, SourceError

from .models import Company, Job, JobSource
from .normalize import contains_term, find_experience, normalize_company, on_site, site_url, url_hash

logger = logging.getLogger(__name__)


# Jobs the user saved, or that came from job alert emails. Their sources have no collector.
MANUAL = "manual"
SITES = {"linkedin.com": "LinkedIn", "naukri.com": "Naukri"}
KEEP_SAVED_JOB = timedelta(days=45)

# On a board too large to read in full, a missing job may still be open, so it is hidden after this time.
KEEP_UNSEEN_JOB = timedelta(days=30)
DETAILS_AT_ONCE = 4

RECENT_DAYS = 30  # The default age limit; JobFilters.jsx has the same one.


class CollectedTooRecently(Exception):
    def __init__(self, retry_at):
        self.retry_at = retry_at
        minutes = max(1, round((retry_at - timezone.now()).total_seconds() / 60))
        super().__init__(f"Collected recently. Try again in about {minutes} min.")


def collect_source(source, force=False):
    """Fetch one source and store its jobs.

    Source failures are recorded on the source, not raised. Returns the refreshed source.
    """
    collector = COLLECTORS[source.collector](source.config)
    now = timezone.now()
    _claim(source, now, collector.min_interval_seconds, force)

    counts = Counter(created=0, updated=0, filtered=0, duplicates=0, failed=0, closed=0)
    seen, error = set(), ""
    known = {}
    if collector.detail_fields:
        jobs = source.jobs.exclude(description="").only("external_id", "title", *collector.detail_fields)
        known = {job.external_id: job for job in jobs}

    def store(postings):
        for posting, is_open in zip(postings, _complete(collector, postings, known)):
            if not is_open:
                seen.discard(posting.external_id)
                continue
            if collector.is_partial and not posting.expires_at:
                posting.expires_at = now + KEEP_UNSEEN_JOB
            try:
                with transaction.atomic():
                    counts[store_posting(source, posting, now, collector.is_complete)] += 1
            except Exception:
                logger.exception("Could not store job %s from %s", posting.external_id, source.slug)
                counts["failed"] += 1

    waiting = []
    try:
        for posting in collector.fetch():
            if posting.external_id in seen:
                continue
            seen.add(posting.external_id)
            if not _is_wanted(posting, source.config):
                counts["filtered"] += 1
                seen.discard(posting.external_id)
                continue
            waiting.append(posting)
            if len(waiting) >= (DETAILS_AT_ONCE * 5 if collector.detail_fields else 1):
                store(waiting)
                waiting = []
        store(waiting)
    except SourceError as exc:
        error = str(exc)
        logger.warning("Collection from %s failed: %s", source.slug, error)
    except Exception:
        error = "Collection stopped because of an unexpected error. See the server log."
        logger.exception("Collection from %s failed", source.slug)

    counts["failed"] += collector.skipped
    if not error and collector.is_complete and not collector.is_partial and not collector.skipped:
        closed = source.jobs.filter(is_active=True).exclude(external_id__in=seen)
        counts["closed"] = closed.update(is_active=False, updated_at=now)
    close_expired_jobs()

    source.last_result = dict(counts)
    source.last_error = error
    fields = ["last_result", "last_error", "updated_at"]
    if not error:
        source.last_succeeded_at = now
        fields.append("last_succeeded_at")
    source.save(update_fields=fields)
    match_collected_jobs(source)
    return source


def _complete(collector, postings, known):
    """Read the missing details of each job. Yields, in order, whether the job is still open."""

    def complete(posting):
        job = known.get(posting.external_id)
        if not job or job.title != posting.title[:300]:
            return collector.complete(posting)
        for name in collector.detail_fields:
            setattr(posting, name, getattr(job, name))
        return True

    if len(postings) < 2:
        yield from map(complete, postings)
        return
    with ThreadPoolExecutor(DETAILS_AT_ONCE) as pool:
        yield from pool.map(complete, postings)


def manual_source(site=""):
    """The source that holds jobs from one of SITES, or from anywhere else."""
    source, _ = JobSource.objects.get_or_create(
        slug=f"{MANUAL}-{site.split('.')[0]}" if site else MANUAL,
        # Not active: there is nothing to collect.
        defaults={"name": SITES.get(site, "Added by you"), "collector": MANUAL, "is_active": False},
    )
    return source


@transaction.atomic
def delete_source(source):
    """Delete a source and its jobs. Jobs with an application, email or tailored resume are kept."""
    in_use = (
        Q(applications__isnull=False) | Q(outreach_emails__isnull=False) | Q(tailored_versions__isnull=False)
    )
    kept = list(source.jobs.filter(in_use).distinct())
    if kept:
        other, now = manual_source(), timezone.now()
        for job in kept:
            # From here on they are like jobs added by hand: nothing reports when they close.
            job.source, job.external_id = other, job.url_hash
            job.expires_at = job.expires_at or now + KEEP_SAVED_JOB
            job.save(update_fields=["source", "external_id", "expires_at", "updated_at"])
    source.jobs.all().delete()
    source.delete()


def save_job(user, *, url, title, company, location="", work_mode="", description=""):
    """Store a job the user found elsewhere and track it as saved. Returns (job, created).

    Saving the same link again corrects a job added by hand. A job collected from
    a company's own board is left as it is.
    """
    url = site_url(url)
    hashed = url_hash(url)
    host = urlsplit(url).hostname
    site = next((site for site in SITES if on_site(host, site)), "")
    now = timezone.now()
    with transaction.atomic():
        source = manual_source(site)
        known = Job.objects.filter(url_hash=hashed).first()
        posting = JobPosting(
            external_id=hashed,
            title=title,
            company=company,
            url=url,
            description=description,
            location=location,
            work_mode=work_mode,
            posted_at=known.posted_at if known else None,
            # Nothing reports when it closes, so it is hidden from All Jobs after a while.
            expires_at=now + KEEP_SAVED_JOB,
        )
        store_posting(source, posting, now, is_direct=True)
        job = Job.objects.get(url_hash=hashed)
    try_refresh_matches(user, [job])
    if not Application.objects.filter(owner=user, job=job).exists():
        set_status(user, job, Application.Status.SAVED)
    return job, known is None


def posted_within(jobs, days):
    """Jobs posted in the last `days` days. Without a posting date, the day it was added counts."""
    return jobs.alias(listed_at=Coalesce("posted_at", "created_at")).filter(
        listed_at__gte=timezone.now() - timedelta(days=days)
    )


def close_expired_jobs():
    now = timezone.now()
    return Job.objects.filter(is_active=True, expires_at__lte=now).update(is_active=False, updated_at=now)


def _claim(source, now, interval, force):
    """Record the attempt atomically, so two requests cannot collect the same source at once."""
    available = JobSource.objects.filter(pk=source.pk)
    if not force:
        available = available.filter(
            Q(last_attempted_at__isnull=True) | Q(last_attempted_at__lte=now - timedelta(seconds=interval))
        )
    if not available.update(last_attempted_at=now):
        source.refresh_from_db()
        raise CollectedTooRecently(source.last_attempted_at + timedelta(seconds=interval))
    source.last_attempted_at = now


def _is_wanted(posting, config):
    return contains_term(posting.title, config.get("title_keywords")) and contains_term(
        posting.location, config.get("locations")
    )


def store_posting(source, posting, now, is_direct):
    company, _ = Company.objects.get_or_create(
        normalized_name=normalize_company(posting.company), defaults={"name": posting.company[:200]}
    )
    hashed = url_hash(posting.url)
    job = Job.objects.filter(source=source, external_id=posting.external_id).first()
    same_url = Job.objects.filter(url_hash=hashed).first()
    if same_url and job is None and same_url.source_id == source.pk:
        job = same_url
    elif same_url and same_url != job:
        return "duplicates"

    if not is_direct:
        # An aggregator copy of a job we already have from the employer's own board.
        original = Job.objects.filter(company=company, title__iexact=posting.title, is_active=True).exclude(
            source__collector=source.collector
        )
        if original.exists():
            if job and job.is_active:
                job.is_active = False
                job.save(update_fields=["is_active", "updated_at"])
            return "duplicates"

    experience_min, experience_max = find_experience(posting.description)
    values = {
        "company": company,
        "external_id": posting.external_id,
        "title": posting.title[:300],
        "description": posting.description,
        "location": posting.location[:300],
        "work_mode": posting.work_mode,
        "experience_min_years": experience_min,
        "experience_max_years": experience_max,
        "salary_min": posting.salary_min,
        "salary_max": posting.salary_max,
        "salary_currency": posting.salary_currency[:3],
        "salary_period": posting.salary_period,
        "posted_at": posting.posted_at,
        "expires_at": posting.expires_at,
        "application_url": posting.url,
        "url_hash": hashed,
        "last_collected_at": now,
        "is_active": True,
    }
    if job is None:
        Job.objects.create(source=source, **values)
        return "created"
    for name, value in values.items():
        setattr(job, name, value)
    job.save()
    return "updated"
