from django.db import transaction
from django.utils import timezone

from apps.matching.models import JobMatch
from apps.resumes.models import TailoredResumeVersion

from .models import Application, StatusChange

# Reaching these means an application was submitted. Contacting HR or asking for a
# referral can happen before applying, so those do not count.
SUBMITTED = {Application.Status.APPLIED, Application.Status.INTERVIEW, Application.Status.OFFERED}


def set_status(user, job, status):
    """Track a job, or move it to another status, and record the change."""
    with transaction.atomic():
        _, created = Application.objects.get_or_create(owner=user, job=job)
        application = Application.objects.select_for_update().get(owner=user, job=job)
        changed = created or application.status != status
        application.status = status
        if status in SUBMITTED and application.applied_at is None:
            application.applied_at = timezone.now()
        elif status == Application.Status.SAVED:
            application.applied_at = None  # Moving back to Saved corrects a mistake.
        if created:
            best = JobMatch.objects.filter(owner=user, job=job, is_recommended=True).first()
            application.resume = best.resume if best else None
            application.tailored_resume = (
                TailoredResumeVersion.objects.filter(owner=user, job=job, status=TailoredResumeVersion.Status.FINAL)
                .order_by("-version_number")
                .first()
            )
        application.save()
        if changed:
            StatusChange.objects.create(application=application, status=status)
    return application


def remove_saved(application):
    """Stop tracking a job. Refuses once there is history worth keeping."""
    if application.status != Application.Status.SAVED or application.applied_at or application.notes:
        return False
    application.delete()
    return True


def timeline(application, emails):
    """Status changes and sent emails, newest first."""
    events = [{"type": "status", "status": c.status, "at": c.created_at} for c in application.status_changes.all()]
    events += [
        {"type": "email", "id": email.pk, "subject": email.subject, "recipient": email.recipient_name or email.recipient_email,
         "at": email.sent_at}
        for email in emails
    ]  # fmt: skip
    return sorted(events, key=lambda event: event["at"], reverse=True)
