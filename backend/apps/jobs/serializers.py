from rest_framework import serializers

from apps.applications.models import Application
from apps.matching.models import JobMatch
from apps.profiles.models import WorkMode
from apps.profiles.serializers import StringListField
from integrations.job_sources import COLLECTORS
from integrations.job_sources.base import SourceError

from .models import Job, JobSource


class FilterConfigSerializer(serializers.Serializer):
    """Optional filters shared by every source. Empty lists keep everything."""

    title_keywords = StringListField(required=False, max_length=50, default=list)
    locations = StringListField(required=False, max_length=50, default=list)


class BoardConfigSerializer(FilterConfigSerializer):
    company = serializers.CharField(max_length=200)
    # Used in a web address, so only plain characters are allowed.
    board = serializers.RegexField(r"^[A-Za-z0-9_-]{1,100}$", error_messages={"invalid": "Use the name from the board's web address."})


class SearchConfigSerializer(FilterConfigSerializer):
    queries = StringListField(min_length=1, max_length=5)
    country = serializers.RegexField(r"^[A-Z]{2}$", required=False, allow_blank=True, default="")


CONFIG_SERIALIZERS = {
    "greenhouse": BoardConfigSerializer,
    "lever": BoardConfigSerializer,
    "himalayas": SearchConfigSerializer,
}


class JobSourceSerializer(serializers.ModelSerializer):
    collector = serializers.ChoiceField(choices=[(key, c.label) for key, c in COLLECTORS.items()])
    collector_label = serializers.SerializerMethodField()
    active_jobs = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = JobSource
        fields = [
            "id",
            "name",
            "collector",
            "collector_label",
            "config",
            "is_active",
            "last_attempted_at",
            "last_succeeded_at",
            "last_error",
            "last_result",
            "active_jobs",
        ]
        read_only_fields = ["name", "last_attempted_at", "last_succeeded_at", "last_error", "last_result"]
        extra_kwargs = {"config": {"required": True}}

    def get_collector_label(self, source):
        return COLLECTORS[source.collector].label

    def validate(self, attrs):
        collector = self.instance.collector if self.instance else attrs["collector"]
        if attrs.get("collector", collector) != collector:
            raise serializers.ValidationError({"collector": "The source type cannot be changed."})
        if "config" not in attrs:
            return attrs
        config = CONFIG_SERIALIZERS[collector](data=attrs["config"])
        if not config.is_valid():
            raise serializers.ValidationError({"config": config.errors})
        attrs["config"] = dict(config.validated_data)

        board = attrs["config"].get("board")
        slug = f"{collector}-{board.lower().replace('_', '-')}"[:50] if board else collector
        if self.instance:
            if slug != self.instance.slug:
                raise serializers.ValidationError({"config": {"board": ["The board cannot be changed. Add a new source."]}})
        else:
            if JobSource.objects.filter(slug=slug).exists():
                field = "board" if board else "queries"
                raise serializers.ValidationError({"config": {field: ["This source has already been added."]}})
            attrs["slug"] = slug
        attrs["name"] = (attrs["config"].get("company") or COLLECTORS[collector].label)[:100]
        return attrs

    def create(self, validated_data):
        # Confirm a company board exists, so a typing mistake is reported immediately.
        if "board" in validated_data["config"]:
            collector = COLLECTORS[validated_data["collector"]](validated_data["config"])
            try:
                next(iter(collector.fetch()), None)
            except SourceError as exc:
                raise serializers.ValidationError({"config": {"board": [str(exc)]}}) from exc
        return super().create(validated_data)


class MatchSerializer(serializers.ModelSerializer):
    score = serializers.FloatField()
    resume = serializers.SerializerMethodField()

    class Meta:
        model = JobMatch
        fields = ["score", "resume", "matching_skills", "missing_skills", "profile_only_skills"]

    def get_resume(self, match):
        return {"id": match.resume_id, "title": match.resume.title}


class MatchDetailSerializer(MatchSerializer):
    class Meta(MatchSerializer.Meta):
        fields = [*MatchSerializer.Meta.fields, "is_recommended", "score_breakdown", "explanation"]


class JobListSerializer(serializers.ModelSerializer):
    """Expects jobs from views.jobs_for_user, which loads the user's matches and status."""

    company = serializers.CharField(source="company.name")
    source = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()
    application_status = serializers.CharField(read_only=True, allow_null=True)
    application_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = Job
        fields = [
            "id",
            "title",
            "company",
            "location",
            "work_mode",
            "experience_min_years",
            "experience_max_years",
            "salary_min",
            "salary_max",
            "salary_currency",
            "salary_period",
            "posted_at",
            "application_url",
            "source",
            "last_collected_at",
            "is_active",
            "match",
            "application_status",
            "application_id",
        ]

    def get_match(self, job):
        best = next((match for match in job.user_matches if match.is_recommended), None)
        return MatchSerializer(best).data if best else None

    def get_source(self, job):
        return COLLECTORS[job.source.collector].label if job.source.collector in COLLECTORS else job.source.name


class JobDetailSerializer(JobListSerializer):
    matches = MatchDetailSerializer(source="user_matches", many=True)

    class Meta(JobListSerializer.Meta):
        fields = [*JobListSerializer.Meta.fields, "description", "matches"]


class JobFilterSerializer(serializers.Serializer):
    """Query parameters of the job list. Empty values are ignored."""

    search = serializers.CharField(required=False, allow_blank=True, max_length=200)
    role = serializers.CharField(required=False, allow_blank=True, max_length=100)
    company = serializers.CharField(required=False, allow_blank=True, max_length=100)
    location = serializers.CharField(required=False, allow_blank=True, max_length=100)
    work_mode = serializers.ChoiceField(choices=WorkMode.choices, required=False, allow_blank=True)
    max_experience = serializers.IntegerField(required=False, min_value=0, max_value=60)
    min_score = serializers.IntegerField(required=False, min_value=0, max_value=100)
    status = serializers.ChoiceField(
        choices=[("none", "Not tracked"), *Application.Status.choices], required=False, allow_blank=True
    )
    source = serializers.UUIDField(required=False)
    sort = serializers.ChoiceField(choices=["match", "latest", "company"], default="match")


class ApplicationStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
