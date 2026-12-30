import uuid

from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.common.models import BaseModel


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)


class WorkMode(models.TextChoices):
    REMOTE = "remote", "Remote"
    HYBRID = "hybrid", "Hybrid"
    ONSITE = "onsite", "On-site"


class UserProfile(BaseModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    total_experience_years = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(60)],
    )
    current_designation = models.CharField(max_length=150, blank=True)
    skills = models.JSONField(default=list, blank=True)
    notice_period_days = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(365)]
    )


class UserPreferences(BaseModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    preferred_roles = models.JSONField(default=list, blank=True)
    preferred_locations = models.JSONField(default=list, blank=True)
    work_modes = models.JSONField(default=list, blank=True)
    min_salary = models.PositiveBigIntegerField(null=True, blank=True)
    max_salary = models.PositiveBigIntegerField(null=True, blank=True)
    salary_currency = models.CharField(max_length=3, default="INR")
    # Empty means the defaults in apps/matching/engine.py.
    matching_weights = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(min_salary__isnull=True)
                | Q(max_salary__isnull=True)
                | Q(min_salary__lte=F("max_salary")),
                name="preferences_salary_range_valid",
            )
        ]
