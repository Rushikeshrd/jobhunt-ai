from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.contacts.models import Contact
from apps.outreach.models import OutreachEmail
from apps.outreach.serializers import AttachmentSerializer
from apps.outreach.services import attachment_options

from .models import Application
from .services import timeline


class ApplicationUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices, required=False)
    notes = serializers.CharField(max_length=10000, allow_blank=True, required=False)
    applied_on = serializers.DateField(allow_null=True, required=False)
    resume = AttachmentSerializer(allow_null=True, required=False)
    contact = serializers.UUIDField(allow_null=True, required=False)

    def validate_applied_on(self, value):
        # One day of slack, because the server's date can be behind the user's.
        if value and value > timezone.now().date() + timedelta(days=1):
            raise serializers.ValidationError("This date is in the future.")
        return value


class ApplicationListSerializer(serializers.ModelSerializer):
    job = serializers.SerializerMethodField()
    resume = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = ["id", "job", "status", "applied_at", "resume", "contact", "notes", "created_at", "updated_at"]

    def get_job(self, application):
        job = application.job
        return {
            "id": job.pk,
            "title": job.title,
            "company": job.company.name,
            "location": job.location,
            "application_url": job.application_url,
            "is_active": job.is_active,
        }

    def get_resume(self, application):
        if version := application.tailored_resume:
            return {"type": "tailored", "id": str(version.pk), "label": f"Tailored, version {version.version_number}"}
        if resume := application.resume:
            return {"type": "original", "id": str(resume.pk), "label": resume.title}
        return None

    def get_contact(self, application):
        if contact := application.contact:
            return {"id": str(contact.pk), "name": contact.name or contact.email, "designation": contact.designation}
        return None


class ApplicationDetailSerializer(ApplicationListSerializer):
    resume_options = serializers.SerializerMethodField()
    contact_options = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()

    class Meta(ApplicationListSerializer.Meta):
        fields = [*ApplicationListSerializer.Meta.fields, "resume_options", "contact_options", "history"]

    def get_resume_options(self, application):
        return attachment_options(application)

    def get_contact_options(self, application):
        contacts = Contact.objects.filter(owner=application.owner, company=application.job.company_id)
        return [{"id": str(c.pk), "label": ", ".join(filter(None, [c.name or c.email, c.designation]))} for c in contacts]

    def get_history(self, application):
        emails = OutreachEmail.objects.filter(
            owner=application.owner, job=application.job, status=OutreachEmail.Status.SENT
        )
        return timeline(application, emails)
