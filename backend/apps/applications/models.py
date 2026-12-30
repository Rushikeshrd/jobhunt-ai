from django.db import models

from apps.common.models import BaseModel, OwnedModel


class Application(OwnedModel):
    class Status(models.TextChoices):
        SAVED = "saved", "Saved"
        APPLIED = "applied", "Applied"
        HR_CONTACTED = "hr_contacted", "HR Contacted"
        REFERRAL_REQUESTED = "referral_requested", "Referral Requested"
        INTERVIEW = "interview", "Interview"
        REJECTED = "rejected", "Rejected"
        OFFERED = "offered", "Offered"

    job = models.ForeignKey("jobs.Job", on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SAVED)
    resume = models.ForeignKey("resumes.Resume", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    tailored_resume = models.ForeignKey(
        "resumes.TailoredResumeVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.SET_NULL, null=True, blank=True, related_name="applications"
    )
    applied_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["owner", "status"], name="application_owner_status_idx")]
        constraints = [
            models.UniqueConstraint(fields=["owner", "job"], name="application_unique_job_per_owner")
        ]


class StatusChange(BaseModel):
    """One step in an application's history. Only ever added."""

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="status_changes")
    status = models.CharField(max_length=20, choices=Application.Status.choices)

    class Meta:
        ordering = ["created_at"]
