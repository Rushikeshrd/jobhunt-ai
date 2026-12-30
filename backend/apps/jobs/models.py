from django.db import models
from django.db.models import F, Q

from apps.common.models import BaseModel
from apps.profiles.models import WorkMode


class Company(BaseModel):
    name = models.CharField(max_length=200)
    normalized_name = models.CharField(max_length=200, unique=True)
    website = models.URLField(max_length=500, blank=True)
    domain = models.CharField(max_length=255, blank=True, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"


class JobSource(BaseModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    collector = models.CharField(max_length=50, help_text="Collector that handles this source")
    config = models.JSONField(default=dict, blank=True, help_text="Non-secret collector settings")
    is_active = models.BooleanField(default=True)
    last_attempted_at = models.DateTimeField(null=True, blank=True)
    last_succeeded_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    last_result = models.JSONField(default=dict, blank=True, help_text="Counts from the last collection")

    class Meta:
        ordering = ["name"]


class Job(BaseModel):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="jobs")
    source = models.ForeignKey(JobSource, on_delete=models.PROTECT, related_name="jobs")
    external_id = models.CharField(max_length=255, blank=True)
    title = models.CharField(max_length=300, db_index=True)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=300, blank=True, db_index=True)
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices, blank=True, db_index=True)
    experience_min_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    experience_max_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    salary_min = models.PositiveBigIntegerField(null=True, blank=True)
    salary_max = models.PositiveBigIntegerField(null=True, blank=True)
    salary_currency = models.CharField(max_length=3, blank=True)
    salary_period = models.CharField(max_length=10, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    application_url = models.URLField(max_length=2000)
    # SHA-256 of the normalized URL: long URLs can exceed PostgreSQL's index size limit.
    url_hash = models.CharField(max_length=64, unique=True)
    last_collected_at = models.DateTimeField()
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = [F("posted_at").desc(nulls_last=True), "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                condition=~Q(external_id=""),
                name="job_unique_external_id_per_source",
            )
        ]
