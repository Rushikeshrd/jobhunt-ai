from datetime import UTC, datetime, time

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.contacts.models import Contact
from apps.outreach.services import choose_resume

from .models import Application
from .serializers import ApplicationDetailSerializer, ApplicationListSerializer, ApplicationUpdateSerializer
from .services import set_status


def _applications(user):
    return Application.objects.filter(owner=user).select_related("job__company", "resume", "tailored_resume", "contact", "owner")


class ApplicationListView(APIView):
    def get(self, request):
        return Response(ApplicationListSerializer(_applications(request.user), many=True).data)


class ApplicationDetailView(APIView):
    def get(self, request, pk):
        return Response(ApplicationDetailSerializer(get_object_or_404(_applications(request.user), pk=pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        application = get_object_or_404(_applications(request.user), pk=pk)
        serializer = ApplicationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        if "status" in values:
            set_status(request.user, application.job, values["status"])
            application.refresh_from_db()
        if "notes" in values:
            application.notes = values["notes"]
        if "applied_on" in values:
            day = values["applied_on"]
            # Noon UTC is the same calendar day almost everywhere.
            application.applied_at = datetime.combine(day, time(12), UTC) if day else None
        if "resume" in values:
            application.tailored_resume, application.resume = choose_resume(application, values["resume"], "resume")
        if "contact" in values:
            application.contact = self._contact(application, values["contact"])
        application.save()
        return self.get(request, pk)

    def delete(self, request, pk):
        """Stop tracking. Sent emails stay in the outreach history."""
        get_object_or_404(_applications(request.user), pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _contact(self, application, contact_id):
        if contact_id is None:
            return None
        contact = Contact.objects.filter(
            owner=application.owner, company=application.job.company_id, pk=contact_id
        ).first()
        if contact is None:
            raise ValidationError({"contact": ["This contact is not available."]})
        return contact
