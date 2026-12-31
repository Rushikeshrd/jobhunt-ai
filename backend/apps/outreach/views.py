import logging
import uuid

from django.db.models import Max, Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.contacts.models import Contact
from apps.jobs.models import Job
from integrations.ai import AIError
from integrations.gmail import GmailError

from . import gmail, services
from .models import OutreachEmail
from .serializers import (
    EmailDetailSerializer,
    EmailListSerializer,
    EmailUpdateSerializer,
    NewEmailSerializer,
    SendSerializer,
)

logger = logging.getLogger(__name__)


class OutreachAPIView(APIView):
    """Reports an AI or Google failure as 502 with a readable message."""

    def handle_exception(self, exc):
        if isinstance(exc, AIError | GmailError):
            return Response({"error": {"message": str(exc), "details": None}}, status=status.HTTP_502_BAD_GATEWAY)
        return super().handle_exception(exc)

    def emails(self):
        services.release_stuck(self.request.user)
        followed_up = Max("follow_ups__sent_at", filter=Q(follow_ups__status=OutreachEmail.Status.SENT))
        return OutreachEmail.objects.filter(owner=self.request.user).annotate(followed_up_at=followed_up).select_related(
            "job__company", "contact", "follows", "resume", "tailored_resume", "owner__profile", "owner__preferences"
        )

    def get_email(self, pk):
        return get_object_or_404(self.emails(), pk=pk)

    def draft_response(self, email, created):
        data = EmailDetailSerializer(self.get_email(email.pk)).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def validated(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class OutreachListView(OutreachAPIView):
    def get(self, request):
        emails = self.emails()
        if job := request.query_params.get("job"):
            try:
                emails = emails.filter(job_id=uuid.UUID(job))
            except ValueError:
                emails = emails.none()
        return Response(EmailListSerializer(emails, many=True).data)

    def post(self, request):
        values = self.validated(NewEmailSerializer)
        job = get_object_or_404(Job.objects.select_related("company"), pk=values["job"])
        contact = get_object_or_404(Contact, pk=values["contact"], owner=request.user)
        email, created = services.create_draft(request.user, job, contact)
        return self.draft_response(email, created)


class OutreachDetailView(OutreachAPIView):
    def get(self, request, email_id):
        return Response(EmailDetailSerializer(self.get_email(email_id)).data)

    def patch(self, request, email_id):
        services.update_draft(self.get_email(email_id), self.validated(EmailUpdateSerializer))
        return Response(EmailDetailSerializer(self.get_email(email_id)).data)

    def delete(self, request, email_id):
        services.delete_draft(self.get_email(email_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class OutreachFollowUpView(OutreachAPIView):
    """Start a draft that follows up a sent email."""

    def post(self, request, email_id):
        return self.draft_response(*services.create_follow_up(self.get_email(email_id)))


class OutreachSuggestView(OutreachAPIView):
    def post(self, request, email_id):
        return Response({"body": services.suggest_body(self.get_email(email_id))})


class OutreachSendView(OutreachAPIView):
    def post(self, request, email_id):
        values = self.validated(SendSerializer)
        services.send(self.get_email(email_id), values["updated_at"])
        # A failure to send is part of the email's state, so it is returned with status 200.
        return Response(EmailDetailSerializer(self.get_email(email_id)).data)


class GmailView(OutreachAPIView):
    def get(self, request):
        return Response(gmail.status(request.user))

    def post(self, request):
        return Response({"url": gmail.start_connection(request.user, read=request.data.get("read") is True)})

    def delete(self, request):
        return Response({"revoked": gmail.disconnect(request.user)})


class GmailTestView(OutreachAPIView):
    def post(self, request):
        return Response({"email": gmail.send_test(request.user)})


class GmailCallbackView(APIView):
    """Google sends the browser here after sign-in. The one-time state stands in for the Origin check."""

    def get(self, request):
        code = request.query_params.get("code", "") if "error" not in request.query_params else ""
        try:
            account = gmail.finish_connection(request.user, request.query_params.get("state", ""), code)
            result = "connected" if account else "cancelled"
        except GmailError as exc:
            logger.warning("Gmail connection failed: %s", exc)
            result = "permission" if "tick the box" in str(exc) else "failed"
        response = HttpResponseRedirect(f"/settings?gmail={result}")
        response["Referrer-Policy"] = "no-referrer"  # The address holds the one-time code.
        response["Cache-Control"] = "no-store"
        return response
