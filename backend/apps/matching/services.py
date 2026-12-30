import logging
from collections import defaultdict
from functools import lru_cache

from django.db import transaction

from apps.jobs.models import Job
from apps.profiles.models import User
from apps.resumes.models import Resume

from .engine import DEFAULT_WEIGHTS, JobFacts, read_candidate, score_match
from .models import JobMatch

logger = logging.getLogger(__name__)


def refresh_matches(user, jobs=None):
    """Recalculate and store matches for the user's reviewed resumes.

    `jobs` limits the work to some jobs; by default every open job is scored.
    """
    if jobs is None:
        jobs = Job.objects.filter(is_active=True)
    with transaction.atomic():
        # Lock the user so two refreshes cannot interleave.
        user = User.objects.select_for_update(of=("self",)).select_related("profile", "preferences").get(pk=user.pk)
        weights = user.preferences.matching_weights or DEFAULT_WEIGHTS
        # Details the user has not checked yet are not trusted for matching.
        resumes = Resume.objects.filter(owner=user, reviewed_at__isnull=False).order_by("created_at")
        candidates = [(resume, _read_candidate(user, resume.parsed_data)) for resume in resumes]

        matches, job_ids = defaultdict(list), []
        for job in jobs:
            job_ids.append(job.pk)
            facts = read_job(job)
            for resume, candidate in candidates:
                result = score_match(facts, candidate, weights)
                matches[job.pk].append(
                    JobMatch(
                        owner=user,
                        job=job,
                        resume=resume,
                        score=result.score,
                        score_breakdown=result.breakdown,
                        matching_skills=result.matching,
                        missing_skills=result.missing,
                        profile_only_skills=result.profile_only,
                        explanation=result.explanation,
                    )
                )
        for group in matches.values():
            max(group, key=lambda match: match.score).is_recommended = True
        JobMatch.objects.filter(owner=user, job_id__in=job_ids).delete()
        JobMatch.objects.bulk_create([match for group in matches.values() for match in group], batch_size=500)
    return len(matches)


def score_content(user, job, content):
    """Score resume content that is not an original resume, such as a tailored version, without storing it."""
    weights = user.preferences.matching_weights or DEFAULT_WEIGHTS
    return score_match(read_job(job), _read_candidate(user, content), weights)


def _read_candidate(user, content):
    profile, preferences = user.profile, user.preferences
    return read_candidate(
        content,
        years=profile.total_experience_years,
        roles=preferences.preferred_roles,
        locations=preferences.preferred_locations,
        work_modes=preferences.work_modes,
        profile_skills=profile.skills,
    )


def read_job(job):
    return _read_job(
        job.title,
        job.location,
        job.work_mode,
        _number(job.experience_min_years),
        _number(job.experience_max_years),
        job.description,
    )


@lru_cache(maxsize=2000)
def _read_job(*fields):
    """Reading a job is the slow part and does not depend on the user, so reuse it."""
    return JobFacts(*fields)


def _number(value):
    return None if value is None else float(value)


def try_refresh_matches(user, jobs=None):
    """Refresh after a user's change that is already saved, without failing that change."""
    try:
        refresh_matches(user, jobs)
    except Exception:
        logger.exception("Matching failed. Run manage.py match_jobs after fixing the cause.")


def match_collected_jobs(source):
    for user in User.objects.filter(profile__isnull=False, preferences__isnull=False):
        try_refresh_matches(user, source.jobs.filter(is_active=True))
