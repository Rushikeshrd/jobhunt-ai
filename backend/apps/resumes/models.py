import uuid
from pathlib import Path

from django.db import models
from django.db.models import Q

from apps.common.models import OwnedModel


def _private_path(folder, owner_id, filename):
    # The user's filename never reaches the disk; only its extension is kept.
    return f"{folder}/{owner_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


def original_resume_path(instance, filename):
    return _private_path("resumes/original", instance.owner_id, filename)


def tailored_resume_path(instance, filename):
    return _private_path("resumes/tailored", instance.owner_id, filename)


class Resume(OwnedModel):
    class Category(models.TextChoices):
        BACKEND = "backend", "Backend Developer"
        FULL_STACK = "full_stack", "Full Stack Developer"
        AI_ML = "ai_ml", "AI / ML Developer"
        OTHER = "other", "Other"

    class FileType(models.TextChoices):
        PDF = "pdf", "PDF"
        DOCX = "docx", "DOCX"

    class ParseStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PARSED = "parsed", "Parsed"
        FAILED = "failed", "Failed"

    title = models.CharField(max_length=150)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    file = models.FileField(upload_to=original_resume_path, max_length=255)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=4, choices=FileType.choices)
    file_size = models.PositiveIntegerField()
    file_sha256 = models.CharField(max_length=64)
    raw_text = models.TextField(blank=True)
    parsed_data = models.JSONField(default=dict, blank=True)
    parse_status = models.CharField(max_length=10, choices=ParseStatus.choices, default=ParseStatus.PENDING)
    parse_error = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "file_sha256"], name="resume_unique_file_per_owner")
        ]


class TailoredResumeVersion(OwnedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        FINAL = "final", "Final"

    job = models.ForeignKey("jobs.Job", on_delete=models.PROTECT, related_name="tailored_versions")
    # The snapshot below keeps this version usable if the original is deleted.
    source_resume = models.ForeignKey(
        Resume, on_delete=models.SET_NULL, null=True, blank=True, related_name="tailored_versions"
    )
    source_title = models.CharField(max_length=150, blank=True)
    source_snapshot = models.JSONField()
    version_number = models.PositiveIntegerField()
    content = models.JSONField()
    change_summary = models.JSONField(default=list, blank=True)
    generated_by = models.CharField(max_length=100, blank=True, help_text="AI provider and model, if used")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    docx_file = models.FileField(upload_to=tailored_resume_path, max_length=255, blank=True)
    pdf_file = models.FileField(upload_to=tailored_resume_path, max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "job", "version_number"], name="tailored_unique_version_per_job"
            ),
            models.CheckConstraint(condition=Q(version_number__gte=1), name="tailored_version_positive"),
        ]
