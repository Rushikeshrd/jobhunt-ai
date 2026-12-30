from django.db import transaction
from rest_framework import serializers

from apps.matching.engine import DEFAULT_WEIGHTS

from .models import UserPreferences, UserProfile, WorkMode


class StringListField(serializers.ListField):
    """List of short strings, trimmed and de-duplicated without regard to case."""

    child = serializers.CharField(max_length=100)

    def to_internal_value(self, data):
        unique = {}
        for item in super().to_internal_value(data):
            unique.setdefault(item.casefold(), item)
        return list(unique.values())


class MatchingWeightsField(serializers.Field):
    """Six whole percentages that add up to 100."""

    def to_representation(self, value):
        return value or DEFAULT_WEIGHTS

    def to_internal_value(self, data):
        if not isinstance(data, dict) or data.keys() != DEFAULT_WEIGHTS.keys():
            raise serializers.ValidationError(f"Give a weight for each of: {', '.join(DEFAULT_WEIGHTS)}.")
        if any(type(value) is not int or not 0 <= value <= 100 for value in data.values()):
            raise serializers.ValidationError("Each weight must be a whole number from 0 to 100.")
        if sum(data.values()) != 100:
            raise serializers.ValidationError(f"Weights must add up to 100. They add up to {sum(data.values())}.")
        return data


class PreferencesSerializer(serializers.ModelSerializer):
    preferred_roles = StringListField(required=False, max_length=50)
    preferred_locations = StringListField(required=False, max_length=50)
    work_modes = serializers.ListField(
        child=serializers.ChoiceField(choices=WorkMode.choices), required=False, max_length=3
    )
    matching_weights = MatchingWeightsField(required=False)
    salary_currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)

    class Meta:
        model = UserPreferences
        fields = [
            "preferred_roles",
            "preferred_locations",
            "work_modes",
            "min_salary",
            "max_salary",
            "salary_currency",
            "matching_weights",
        ]

    def validate_work_modes(self, value):
        return list(dict.fromkeys(value))

    def validate(self, attrs):
        minimum = attrs.get("min_salary", getattr(self.instance, "min_salary", None))
        maximum = attrs.get("max_salary", getattr(self.instance, "max_salary", None))
        if minimum is not None and maximum is not None and minimum > maximum:
            raise serializers.ValidationError({"max_salary": "Maximum must be at least the minimum salary."})
        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    skills = StringListField(required=False, max_length=200)

    class Meta:
        model = UserProfile
        fields = [
            "full_name",
            "email",
            "total_experience_years",
            "current_designation",
            "skills",
            "notice_period_days",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]


def update_profile(user, data):
    """Validate and save both sections together, so a bad field saves nothing."""
    if not isinstance(data, dict):
        raise serializers.ValidationError("Expected a JSON object.")
    sections = {
        "profile": ProfileSerializer(user.profile, data=data.get("profile", {}), partial=True),
        "preferences": PreferencesSerializer(user.preferences, data=data.get("preferences", {}), partial=True),
    }
    errors = {name: s.errors for name, s in sections.items() if not s.is_valid()}
    if errors:
        raise serializers.ValidationError(errors)
    with transaction.atomic():
        for serializer in sections.values():
            serializer.save()


def serialize_profile(user):
    return {
        "profile": ProfileSerializer(user.profile).data,
        "preferences": PreferencesSerializer(user.preferences).data,
    }
