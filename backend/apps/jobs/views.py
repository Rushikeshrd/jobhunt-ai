from django.db.models import Count, F, IntegerField, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.applications.models import Application
from apps.applications.services import remove_saved, set_status
from apps.contacts.models import Contact
from apps.matching.engine import place_names
from apps.matching.models import JobMatch
from integrations.gmail import GmailError

from .alerts import import_alerts
from .models import Job, JobSource
from .serializers import (
    ApplicationStatusSerializer,
    JobDetailSerializer,
    JobFilterSerializer,
    JobListSerializer,
    JobSourceSerializer,
    SaveJobSerializer,
)
from .services import MANUAL, CollectedTooRecently, close_expired_jobs, collect_source, delete_source, posted_within, save_job


class JobPagination(PageNumberPagination):
    page_size = 25


def jobs_for_user(user):
    """Jobs with the user's matches, best score, application status and number of contacts at the company."""
    contacts = (
        Contact.objects.filter(owner=user, company=OuterRef("company"))
        .order_by()
        .values("company")
        .annotate(total=Count("pk"))
        .values("total")
    )
    best = JobMatch.objects.filter(owner=user, job=OuterRef("pk"), is_recommended=True)
    application = Application.objects.filter(owner=user, job=OuterRef("pk"))
    matches = JobMatch.objects.filter(owner=user).select_related("resume").order_by("-is_recommended", "-score")
    return (
        Job.objects.select_related("company", "source")
        .annotate(
            best_score=Subquery(best.values("score")[:1]),
            application_status=Subquery(application.values("status")[:1]),
            application_id=Subquery(application.values("pk")[:1]),
            contact_count=Coalesce(Subquery(contacts, output_field=IntegerField()), 0),
        )
        .prefetch_related(Prefetch("matches", queryset=matches, to_attr="user_matches"))
    )


NEWEST = [F("posted_at").desc(nulls_last=True), "-created_at"]
SORTING = {
    "match": [F("best_score").desc(nulls_last=True), *NEWEST],
    "latest": NEWEST,
    "company": ["company__name", *NEWEST],
}


def filter_jobs(jobs, filters):
    for word in filters.get("search", "").split()[:10]:
        jobs = jobs.filter(Q(title__icontains=word) | Q(company__name__icontains=word) | Q(location__icontains=word))
    for word in filters.get("role", "").split()[:10]:
        jobs = jobs.filter(title__icontains=word)
    if company := filters.get("company"):
        jobs = jobs.filter(company__name__icontains=company)
    if location := filters.get("location"):
        places = Q()
        for name in place_names(location):  # Bangalore also finds Bengaluru.
            places |= Q(location__icontains=name)
        jobs = jobs.filter(places)
    if work_mode := filters.get("work_mode"):
        jobs = jobs.filter(work_mode=work_mode)
    if (years := filters.get("max_experience")) is not None:
        # Jobs that do not state their experience stay visible.
        jobs = jobs.filter(Q(experience_min_years__isnull=True) | Q(experience_min_years__lte=years))
    if days := filters.get("posted_within"):
        jobs = posted_within(jobs, days)
    if min_score := filters.get("min_score"):
        jobs = jobs.filter(best_score__gte=min_score)
    if application_status := filters.get("status"):
        jobs = jobs.filter(application_status=None if application_status == "none" else application_status)
    if source := filters.get("source"):
        jobs = jobs.filter(source_id=source)
    return jobs.order_by(*SORTING[filters["sort"]], "pk")


class JobListView(generics.ListAPIView):
    """Open jobs with their best match (see JobFilterSerializer), and saving a job found elsewhere."""

    serializer_class = JobListSerializer
    pagination_class = JobPagination

    def get_queryset(self):
        given = {name: value for name, value in self.request.query_params.items() if value != ""}
        filters = JobFilterSerializer(data=given)
        filters.is_valid(raise_exception=True)
        close_expired_jobs()
        jobs = jobs_for_user(self.request.user).filter(is_active=True).defer("description")
        return filter_jobs(jobs, filters.validated_data)

    def post(self, request):
        serializer = SaveJobSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job, created = save_job(request.user, **serializer.validated_data)
        return Response(
            {"id": job.pk, "created": created}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class ImportAlertsView(APIView):
    """Add jobs from the LinkedIn alert emails in the connected Gmail."""

    def post(self, request):
        try:
            return Response(import_alerts(request.user))
        except GmailError as exc:
            return Response({"error": {"message": str(exc), "details": None}}, status=status.HTTP_502_BAD_GATEWAY)


class JobDetailView(generics.RetrieveAPIView):
    serializer_class = JobDetailSerializer

    def get_queryset(self):
        return jobs_for_user(self.request.user)


class JobApplicationView(APIView):
    """Set or clear the user's status for a job."""

    def put(self, request, pk):
        job = get_object_or_404(Job, pk=pk)
        serializer = ApplicationStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = set_status(request.user, job, serializer.validated_data["status"])
        return Response({"application_status": application.status, "application_id": application.pk})

    def delete(self, request, pk):
        application = Application.objects.filter(owner=request.user, job_id=pk).first()
        if application and not remove_saved(application):
            message = "Only a saved job can be removed. This one already has application history."
            return Response({"error": {"message": message, "details": None}}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _sources(sources=None):
    """By default, sources that can be collected and changed. Saved jobs have sources of their own, with nothing to set."""
    sources = JobSource.objects.exclude(collector=MANUAL) if sources is None else sources
    return sources.annotate(active_jobs=Count("jobs", filter=Q(jobs__is_active=True))).order_by("name")


class JobSourceListView(APIView):
    def get(self, request):
        # Includes the sources of saved jobs, so jobs can be filtered by them.
        return Response(JobSourceSerializer(_sources(JobSource.objects.all()), many=True).data)

    def post(self, request):
        serializer = JobSourceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class JobSourceDetailView(APIView):
    def patch(self, request, source_id):
        source = get_object_or_404(_sources(), pk=source_id)
        serializer = JobSourceSerializer(source, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, source_id):
        delete_source(get_object_or_404(_sources(), pk=source_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class CollectJobSourceView(APIView):
    """Collect one source now. Source failures are reported in last_error with status 200."""

    def post(self, request, source_id):
        source = get_object_or_404(_sources(), pk=source_id, is_active=True)
        try:
            collect_source(source)
        except CollectedTooRecently as exc:
            return Response({"error": {"message": str(exc), "details": None}}, status=status.HTTP_409_CONFLICT)
        return Response(JobSourceSerializer(_sources().get(pk=source.pk)).data)
