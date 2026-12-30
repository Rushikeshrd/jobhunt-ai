from rest_framework import serializers

from .models import OutreachEmail
from .services import UNSENT, attached_content, attachment_options
from .writing import find_warnings


class NewEmailSerializer(serializers.Serializer):
    job = serializers.UUIDField()
    contact = serializers.UUIDField()


class AttachmentSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=["tailored", "original"])
    id = serializers.UUIDField()


class EmailUpdateSerializer(serializers.Serializer):
    # Line breaks in a subject could add headers to the message.
    subject = serializers.RegexField(r"^[^\r\n]+$", max_length=300, required=False)
    body = serializers.CharField(max_length=10000, required=False)
    attachment = AttachmentSerializer(required=False, allow_null=True)


class SendSerializer(serializers.Serializer):
    confirmed = serializers.BooleanField()
    updated_at = serializers.DateTimeField()

    def validate_confirmed(self, value):
        if not value:
            raise serializers.ValidationError("Confirm that you want to send this email.")
        return value


class EmailListSerializer(serializers.ModelSerializer):
    job = serializers.SerializerMethodField()

    class Meta:
        model = OutreachEmail
        fields = ["id", "kind", "job", "recipient_name", "recipient_email", "subject", "attachment_filename", "status",
                  "sent_at", "error_message", "created_at", "updated_at"]  # fmt: skip

    def get_job(self, email):
        return {"id": email.job_id, "title": email.job.title, "company": email.job.company.name}


class EmailDetailSerializer(EmailListSerializer):
    attachment = serializers.SerializerMethodField()
    attachment_options = serializers.SerializerMethodField()
    warnings = serializers.SerializerMethodField()
    previous_emails = serializers.SerializerMethodField()

    class Meta(EmailListSerializer.Meta):
        fields = [*EmailListSerializer.Meta.fields, "body", "attachment", "attachment_options", "warnings", "previous_emails"]

    def get_attachment(self, email):
        if email.tailored_resume_id:
            return {"type": "tailored", "id": str(email.tailored_resume_id)}
        return {"type": "original", "id": str(email.resume_id)} if email.resume_id else None

    def get_attachment_options(self, email):
        return attachment_options(email) if email.status in UNSENT else []

    def get_warnings(self, email):
        return find_warnings(email, email.owner, attached_content(email)) if email.status in UNSENT else []

    def get_previous_emails(self, email):
        """Emails already sent to this address, so the user does not write twice by accident."""
        sent = OutreachEmail.objects.filter(
            owner=email.owner, recipient_email=email.recipient_email, status=OutreachEmail.Status.SENT
        ).exclude(pk=email.pk)
        return [{"id": str(e.pk), "subject": e.subject, "sent_at": e.sent_at} for e in sent.order_by("-sent_at")[:5]]
