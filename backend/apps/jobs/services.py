import logging
from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.matching.services import match_collected_jobs
from integrations.job_sources import COLLECTORS
from integrations.job_sources.base import SourceError

from .models import Company, Job, JobSource
from .normalize import contains_term, find_experience, normalize_company, url_hash

logger = logging.getLogger(__name__)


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
    try:
        for posting in collector.fetch():
            if posting.external_id in seen:
                continue
            seen.add(posting.external_id)
            if not _is_wanted(posting, source.config):
                counts["filtered"] += 1
                seen.discard(posting.external_id)
                continue
            try:
                with transaction.atomic():
                    counts[_store(source, posting, now, collector.is_complete)] += 1
            except Exception:
                logger.exception("Could not store job %s from %s", posting.external_id, source.slug)
                counts["failed"] += 1
    except SourceError as exc:
        error = str(exc)
        logger.warning("Collection from %s failed: %s", source.slug, error)
    except Exception:
        error = "Collection stopped because of an unexpected error. See the server log."
        logger.exception("Collection from %s failed", source.slug)

    counts["failed"] += collector.skipped
    if not error and collector.is_complete and not collector.skipped:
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


def _store(source, posting, now, is_direct):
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
