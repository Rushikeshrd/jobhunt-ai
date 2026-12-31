from django.conf import settings

from apps.applications.models import Application
from apps.jobs.models import Job
from apps.jobs.services import RECENT_DAYS, posted_within
from apps.matching.models import JobMatch
from apps.outreach.models import OutreachEmail


def dashboard_summary(user):
    applications = Application.objects.filter(owner=user)
    return {
        "total_jobs": Job.objects.filter(is_active=True).count(),
        "relevant_jobs": JobMatch.objects.filter(
            owner=user,
            is_recommended=True,
            job__in=posted_within(Job.objects.filter(is_active=True), RECENT_DAYS),
            score__gte=settings.RELEVANT_MATCH_THRESHOLD,
        ).count(),
        "saved_jobs": applications.filter(status=Application.Status.SAVED).count(),
        # applied_at survives later status changes such as Interview or Rejected.
        "applications_submitted": applications.filter(applied_at__isnull=False).count(),
        "emails_sent": OutreachEmail.objects.filter(owner=user, status=OutreachEmail.Status.SENT).count(),
        "relevant_threshold": settings.RELEVANT_MATCH_THRESHOLD,
    }
