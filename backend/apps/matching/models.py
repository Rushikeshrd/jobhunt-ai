from django.db import models
from django.db.models import Q

from apps.common.models import OwnedModel


class JobMatch(OwnedModel):
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="matches")
    resume = models.ForeignKey("resumes.Resume", on_delete=models.CASCADE, related_name="matches")
    score = models.DecimalField(max_digits=5, decimal_places=2)
    score_breakdown = models.JSONField(default=dict)
    matching_skills = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    # In the user's profile, but not shown on this resume.
    profile_only_skills = models.JSONField(default=list)
    explanation = models.TextField(blank=True)
    is_recommended = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "job matches"
        indexes = [models.Index(fields=["owner", "is_recommended", "-score"], name="match_owner_rec_score_idx")]
        constraints = [
            models.UniqueConstraint(fields=["owner", "job", "resume"], name="match_unique_job_resume"),
            models.UniqueConstraint(
                fields=["owner", "job"],
                condition=Q(is_recommended=True),
                name="match_one_recommended_per_job",
            ),
            models.CheckConstraint(condition=Q(score__gte=0, score__lte=100), name="match_score_0_to_100"),
        ]
