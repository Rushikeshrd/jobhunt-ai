from django.db import models
from django.db.models import Q

from apps.common.models import OwnedModel


class OutreachEmail(OwnedModel):
    class Kind(models.TextChoices):
        HR = "hr", "Contact HR"
        REFERRAL = "referral", "Ask for Referral"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    job = models.ForeignKey("jobs.Job", on_delete=models.PROTECT, related_name="outreach_emails")
    application = models.ForeignKey(
        "applications.Application", on_delete=models.SET_NULL, null=True, blank=True, related_name="outreach_emails"
    )
    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.SET_NULL, null=True, blank=True, related_name="outreach_emails"
    )
    # The first email of the conversation, when this one follows it up.
    follows = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="follow_ups")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # Copied from the contact, so history stays complete if the contact is deleted.
    recipient_name = models.CharField(max_length=200, blank=True)
    recipient_email = models.EmailField()
    subject = models.CharField(max_length=300)
    body = models.TextField()
    resume = models.ForeignKey("resumes.Resume", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    tailored_resume = models.ForeignKey(
        "resumes.TailoredResumeVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Kept as text so history still shows what was attached after a resume is deleted.
    attachment_filename = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    approved_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    gmail_message_id = models.CharField(max_length=255, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "status"], name="outreach_owner_status_idx")]
        constraints = [
            models.CheckConstraint(
                condition=~Q(status__in=["sending", "sent"]) | Q(approved_at__isnull=False),
                name="outreach_send_requires_approval",
            ),
            models.CheckConstraint(
                condition=~Q(status="sent") | Q(sent_at__isnull=False), name="outreach_sent_requires_timestamp"
            ),
        ]


class GmailAccount(OwnedModel):
    """The connected Gmail account, or a sign-in in progress. Never expose this model through the API."""

    email = models.EmailField(blank=True)
    encrypted_token = models.TextField(blank=True, help_text="Refresh token, encrypted with a key from DJANGO_SECRET_KEY")
    needs_reconnect = models.BooleanField(default=False)
    can_read = models.BooleanField(default=False, help_text="The user also allowed reading, for job alerts")
    pending_state = models.CharField(max_length=100, blank=True)
    pending_verifier = models.CharField(max_length=128, blank=True)
    pending_since = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner"], name="gmail_one_account_per_owner")]
