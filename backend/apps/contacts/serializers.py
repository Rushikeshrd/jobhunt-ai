from rest_framework import serializers

from apps.jobs.models import Job
from integrations.contact_discovery import PROVIDERS
from integrations.contact_discovery.base import ACCEPTS_ALL

from .models import Contact, ContactSearch


def provider_label(key):
    return PROVIDERS[key].label if key in PROVIDERS else key


class ContactSerializer(serializers.ModelSerializer):
    can_email = serializers.BooleanField(read_only=True)
    cannot_confirm = serializers.SerializerMethodField()
    provider_label = serializers.SerializerMethodField()
    last_emailed_at = serializers.SerializerMethodField()
    last_email_id = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ["id", "name", "designation", "email", "contact_type", "profile_url", "source_url", "provider",
                  "provider_label", "verification_status", "status_note", "can_email", "cannot_confirm", "discovered_at",
                  "last_emailed_at", "last_email_id", "bounced_at"]  # fmt: skip

    def get_cannot_confirm(self, contact):
        """The address was checked, and checking it again would only cost another credit."""
        return contact.verification_status == Contact.VerificationStatus.UNVERIFIED and ACCEPTS_ALL in contact.status_note

    def get_provider_label(self, contact):
        return provider_label(contact.provider)

    def get_last_emailed_at(self, contact):
        # Only present on contacts loaded through services.with_last_email.
        return getattr(contact, "last_emailed_at", None)

    def get_last_email_id(self, contact):
        return getattr(contact, "last_email_id", None)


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


class DirectoryContactSerializer(NewContactSerializer):
    company = serializers.CharField(max_length=200)


class DirectoryJobSerializer(serializers.ModelSerializer):
    application_status = serializers.CharField(allow_null=True)

    class Meta:
        model = Job
        fields = ["id", "title", "location", "application_status"]


class DirectoryCompanySerializer(serializers.Serializer):
    id = serializers.UUIDField(source="company.pk")
    name = serializers.CharField(source="company.name")
    domain = serializers.CharField(source="company.domain")
    contacts = ContactSerializer(many=True)
    jobs = DirectoryJobSerializer(many=True)


class DomainSerializer(serializers.Serializer):
    domain = serializers.CharField(max_length=500)


class SearchRequestSerializer(serializers.Serializer):
    contact_type = serializers.ChoiceField(choices=Contact.ContactType.choices)
    provider = serializers.ChoiceField(choices=list(PROVIDERS), allow_blank=True, default="")


class ContactSearchSerializer(serializers.ModelSerializer):
    # Who answered: all that were asked when nobody was found, otherwise ending with the one that found them.
    providers = serializers.SerializerMethodField()

    def get_providers(self, search):
        return [provider_label(key) for key in search.provider.split(",")]

    class Meta:
        model = ContactSearch
        fields = ["contact_type", "providers", "domain", "result_count", "searched_at"]
