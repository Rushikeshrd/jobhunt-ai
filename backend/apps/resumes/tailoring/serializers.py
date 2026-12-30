from rest_framework import serializers

from apps.matching.services import score_content

from ..models import TailoredResumeVersion
from ..serializers import ParsedResumeSerializer
from .builder import find_warnings


class TailorRequestSerializer(serializers.Serializer):
    job = serializers.UUIDField()
    resume = serializers.UUIDField()
    use_ai = serializers.BooleanField()


class ContentUpdateSerializer(serializers.Serializer):
    content = ParsedResumeSerializer()


class FinalizeSerializer(serializers.Serializer):
    confirmed = serializers.BooleanField()

    def validate_confirmed(self, value):
        if not value:
            raise serializers.ValidationError("Confirm that everything in this resume is true.")
        return value


class TailoredListSerializer(serializers.ModelSerializer):
    job = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()

    class Meta:
        model = TailoredResumeVersion
        fields = ["id", "job", "version_number", "status", "source_resume", "source_title", "generated_by", "created_at",
                  "updated_at", "match"]  # fmt: skip

    def get_job(self, version):
        return {"id": version.job_id, "title": version.job.title, "company": version.job.company.name}

    def get_match(self, version):
        # Calculated on request, so it always follows the current text, profile and weights.
        result = score_content(version.owner, version.job, version.content)
        original = score_content(version.owner, version.job, version.source_snapshot)
        return {
            "score": result.score,
            "original_score": original.score,
            "score_breakdown": result.breakdown,
            "matching_skills": result.matching,
            "missing_skills": result.missing,
            "profile_only_skills": result.profile_only,
        }


class TailoredDetailSerializer(TailoredListSerializer):
    warnings = serializers.SerializerMethodField()

    class Meta(TailoredListSerializer.Meta):
        fields = [*TailoredListSerializer.Meta.fields, "content", "source_snapshot", "change_summary", "warnings"]

    def get_warnings(self, version):
        return find_warnings(version.content, version.source_snapshot, version.owner.profile.skills)
