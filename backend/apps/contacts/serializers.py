from rest_framework import serializers

from .models import Contact, ContactSearch


class ContactSerializer(serializers.ModelSerializer):
    can_email = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ["id", "name", "designation", "email", "contact_type", "profile_url", "source_url", "provider",
                  "verification_status", "status_note", "can_email", "discovered_at"]  # fmt: skip

    def get_can_email(self, contact):
        return contact.verification_status in Contact.SENDABLE_STATUSES


class NewContactSerializer(serializers.Serializer):
    contact_type = serializers.ChoiceField(choices=Contact.ContactType.choices)
    name = serializers.CharField(max_length=200, allow_blank=True, default="")
    designation = serializers.CharField(max_length=200, allow_blank=True, default="")
    email = serializers.EmailField(allow_blank=True, default="")
    profile_url = serializers.URLField(max_length=500, allow_blank=True, default="")
    source_url = serializers.URLField(max_length=1000, allow_blank=True, default="")

    def validate(self, attrs):
        if not attrs["name"] and not attrs["email"]:
            raise serializers.ValidationError({"name": ["Enter a name or an email."]})
        if not attrs["email"] and not attrs["profile_url"] and not attrs["source_url"]:
            raise serializers.ValidationError({"profile_url": ["Without an email, add a profile or source link."]})
        for field in ("profile_url", "source_url"):
            if attrs[field] and not attrs[field].lower().startswith(("http://", "https://")):
                raise serializers.ValidationError({field: ["Enter a web address starting with https://."]})
        return attrs


class DomainSerializer(serializers.Serializer):
    domain = serializers.CharField(max_length=500)


class SearchRequestSerializer(serializers.Serializer):
    contact_type = serializers.ChoiceField(choices=Contact.ContactType.choices)


class ContactSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactSearch
        fields = ["contact_type", "domain", "result_count", "searched_at"]
