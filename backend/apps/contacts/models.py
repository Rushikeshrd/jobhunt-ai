from django.db import models
from django.db.models import Q

from apps.common.models import OwnedModel


class Contact(OwnedModel):
    class ContactType(models.TextChoices):
        HR = "hr", "HR / Talent Acquisition"
        EMPLOYEE = "employee", "Employee / Referral"

    class VerificationStatus(models.TextChoices):
        VERIFIED = "verified", "Verified"
        PUBLIC = "public", "Public"
        UNVERIFIED = "unverified", "Unverified"
        INVALID = "invalid", "Invalid"
        NOT_FOUND = "not_found", "Not Found"

    # Only these may be emailed. Unverified is allowed because checking costs credits; the user is warned first.
    SENDABLE_STATUSES = (VerificationStatus.VERIFIED, VerificationStatus.PUBLIC, VerificationStatus.UNVERIFIED)

    @property
    def can_email(self):
        return bool(self.email) and self.verification_status in self.SENDABLE_STATUSES

    company = models.ForeignKey("jobs.Company", on_delete=models.PROTECT, related_name="contacts")
    name = models.CharField(max_length=200, blank=True)
    designation = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    contact_type = models.CharField(max_length=10, choices=ContactType.choices)
    profile_url = models.URLField(max_length=500, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    provider = models.CharField(max_length=50, blank=True)
    verification_status = models.CharField(
        max_length=12, choices=VerificationStatus.choices, default=VerificationStatus.UNVERIFIED
    )
    status_note = models.CharField(max_length=300, blank=True, help_text="Why the contact has this status")
    discovered_at = models.DateTimeField()
    bounced_at = models.DateTimeField(null=True, blank=True, help_text="When the user reported that an email bounced")

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["owner", "company", "contact_type"], name="contact_owner_company_type_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "company", "email"], condition=~Q(email=""), name="contact_unique_email"
            ),
            models.CheckConstraint(
                condition=~Q(verification_status__in=["verified", "public"]) | ~Q(email=""),
                name="contact_sendable_requires_email",
            ),
        ]


class ContactSearch(OwnedModel):
    """The last lookup for a company, so an empty result is remembered and not paid for again."""

    company = models.ForeignKey("jobs.Company", on_delete=models.CASCADE, related_name="contact_searches")
    contact_type = models.CharField(max_length=10, choices=Contact.ContactType.choices)
    provider = models.CharField(max_length=50)
    domain = models.CharField(max_length=255)
    result_count = models.PositiveIntegerField()
    searched_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "company", "contact_type"], name="contact_search_unique")
        ]
