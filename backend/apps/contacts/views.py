from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import Company, Job
from integrations.contact_discovery import ContactError, get_providers

from . import services
from .models import Contact, ContactSearch
from .serializers import (
    ContactSearchSerializer,
    ContactSerializer,
    DirectoryCompanySerializer,
    DirectoryContactSerializer,
    DomainSerializer,
    NewContactSerializer,
    SearchRequestSerializer,
)


def provider_options():
    return [{"key": provider.key, "label": provider.label} for provider in get_providers()]


class ContactAPIView(APIView):
    """Reports a provider failure as 502 with a readable message."""

    def handle_exception(self, exc):
        if isinstance(exc, ContactError):
            return Response({"error": {"message": str(exc), "details": None}}, status=status.HTTP_502_BAD_GATEWAY)
        return super().handle_exception(exc)

    def get_job(self, pk):
        return get_object_or_404(Job.objects.select_related("company"), pk=pk)

    def get_contact(self, pk):
        return get_object_or_404(Contact.objects.select_related("company"), pk=pk, owner=self.request.user)

    def validated(self, serializer_class):
        serializer = serializer_class(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class ContactDirectoryView(ContactAPIView):
    """Every saved contact, grouped by company."""

    def get(self, request):
        return Response(
            {
                "providers": provider_options(),
                "companies": DirectoryCompanySerializer(services.directory(request.user), many=True).data,
                "company_names": Company.objects.order_by("name").values_list("name", flat=True),
            }
        )

    def post(self, request):
        values = self.validated(DirectoryContactSerializer)
        contact = services.add_to_directory(request.user, values.pop("company"), values)
        return Response(ContactSerializer(contact).data, status=status.HTTP_201_CREATED)


class JobContactsView(ContactAPIView):
    def get(self, request, pk):
        job = self.get_job(pk)
        own = {"owner": request.user, "company": job.company}
        contacts = services.rank_contacts(services.with_last_email(Contact.objects.filter(**own), job), job)
        return Response(
            {
                "providers": provider_options(),
                "domain": job.company.domain,
                "likely_domain": services.likely_domain(job),
                "searches": ContactSearchSerializer(ContactSearch.objects.filter(**own), many=True).data,
                "contacts": ContactSerializer(contacts, many=True).data,
            }
        )

    def post(self, request, pk):
        contact = services.add_contact(request.user, self.get_job(pk).company, self.validated(NewContactSerializer))
        return Response(ContactSerializer(contact).data, status=status.HTTP_201_CREATED)


class CompanyDomainView(ContactAPIView):
    def get(self, request, pk):
        return Response(services.suggest_domains(self.get_job(pk).company))

    def put(self, request, pk):
        company = self.get_job(pk).company
        services.set_domain(request.user, company, self.validated(DomainSerializer)["domain"])
        return Response({"domain": company.domain})


class ContactSearchView(ContactAPIView):
    def post(self, request, pk):
        values = self.validated(SearchRequestSerializer)
        search, problems = services.search_contacts(
            request.user, self.get_job(pk).company, values["contact_type"], values["provider"]
        )
        return Response({**ContactSearchSerializer(search).data, "problems": problems})


class ContactDetailView(ContactAPIView):
    def delete(self, request, contact_id):
        self.get_contact(contact_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContactVerifyView(ContactAPIView):
    def post(self, request, contact_id):
        return Response(ContactSerializer(services.verify_contact(self.get_contact(contact_id))).data)


class ContactBouncedView(ContactAPIView):
    """POST reports a bounce and DELETE undoes it."""

    def post(self, request, contact_id):
        return Response(ContactSerializer(services.set_bounced(self.get_contact(contact_id), True)).data)

    def delete(self, request, contact_id):
        return Response(ContactSerializer(services.set_bounced(self.get_contact(contact_id), False)).data)


class ContactFindEmailView(ContactAPIView):
    def post(self, request, contact_id):
        return Response(ContactSerializer(services.find_email(self.get_contact(contact_id))).data)
