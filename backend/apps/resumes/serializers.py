from rest_framework import serializers

from .models import Resume


class TextField(serializers.CharField):
    def __init__(self, max_length=300, **kwargs):
        super().__init__(max_length=max_length, allow_blank=True, default="", **kwargs)


class TextListField(serializers.ListField):
    """List of strings; blank entries are dropped."""

    def __init__(self, item_length=2000, **kwargs):
        super().__init__(
            child=serializers.CharField(max_length=item_length, allow_blank=True), max_length=200, default=list, **kwargs
        )

    def to_internal_value(self, data):
        return [item for item in super().to_internal_value(data) if item]


class ContactSerializer(serializers.Serializer):
    name = TextField()
    email = TextField()
    phone = TextField(max_length=50)
    location = TextField()
    links = TextListField(item_length=500)


class ExperienceSerializer(serializers.Serializer):
    title = TextField()
    company = TextField()
    location = TextField()
    start_date = TextField(max_length=50)
    end_date = TextField(max_length=50)
    description = TextListField()


class EducationSerializer(serializers.Serializer):
    degree = TextField()
    institution = TextField()
    start_date = TextField(max_length=50)
    end_date = TextField(max_length=50)
    details = TextListField()


class ProjectSerializer(serializers.Serializer):
    name = TextField()
    link = TextField(max_length=500)
    technologies = TextListField(item_length=200)
    description = TextListField()


class ParsedResumeSerializer(serializers.Serializer):
    """The structure of Resume.parsed_data. Matching and tailoring rely on it."""

    contact = ContactSerializer()
    summary = TextField(max_length=5000)
    skills = TextListField(item_length=200)
    experience = ExperienceSerializer(many=True)
    education = EducationSerializer(many=True)
    projects = ProjectSerializer(many=True)
    certifications = TextListField()
    achievements = TextListField()
    other = TextField(max_length=20000)


class ResumeListSerializer(serializers.ModelSerializer):
    skills_count = serializers.SerializerMethodField()

    class Meta:
        model = Resume
        fields = [
            "id",
            "title",
            "category",
            "original_filename",
            "file_type",
            "file_size",
            "parse_status",
            "parse_error",
            "reviewed_at",
            "skills_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [f for f in fields if f not in ("title", "category")]

    def get_skills_count(self, resume):
        return len(resume.parsed_data.get("skills", []))


class ResumeDetailSerializer(ResumeListSerializer):
    parsed_data = serializers.JSONField(required=False)

    class Meta(ResumeListSerializer.Meta):
        fields = [*ResumeListSerializer.Meta.fields, "parsed_data", "raw_text"]
        read_only_fields = [*ResumeListSerializer.Meta.read_only_fields, "raw_text"]

    def validate_parsed_data(self, value):
        # Validated separately: as a nested field it would inherit partial=True from
        # PATCH, and missing sections would be saved as lost data.
        serializer = ParsedResumeSerializer(data=value)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class ResumeUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    title = serializers.CharField(max_length=150, required=False, allow_blank=True)
    category = serializers.ChoiceField(choices=Resume.Category.choices, default=Resume.Category.OTHER)


class ResumeReplaceSerializer(serializers.Serializer):
    file = serializers.FileField()
