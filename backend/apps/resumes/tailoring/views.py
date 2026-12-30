import uuid

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import Job
from integrations.ai import AIError, get_provider

from ..models import Resume, TailoredResumeVersion
from . import services
from .serializers import (
    ContentUpdateSerializer,
    FinalizeSerializer,
    TailoredDetailSerializer,
    TailoredListSerializer,
    TailorRequestSerializer,
)


def _versions(request):
    return TailoredResumeVersion.objects.filter(owner=request.user).select_related(
        "job__company", "owner__profile", "owner__preferences"
    )


class AIStatusView(APIView):
    def get(self, request):
        provider = get_provider()
        return Response(
            {"available": provider is not None, "name": f"{provider.label} {provider.model}" if provider else ""}
        )


class TailoredListView(APIView):
    def get(self, request):
        versions = _versions(request).defer("change_summary")
        if job := request.query_params.get("job"):
            try:
                versions = versions.filter(job_id=uuid.UUID(job))
            except ValueError:
                versions = versions.none()
        return Response(TailoredListSerializer(versions, many=True).data)

    def post(self, request):
        serializer = TailorRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        job = get_object_or_404(Job.objects.select_related("company"), pk=values["job"])
        resume = get_object_or_404(Resume, pk=values["resume"], owner=request.user)
        try:
            version = services.create_tailored(request.user, job, resume, values["use_ai"])
        except AIError as exc:
            return Response({"error": {"message": str(exc), "details": None}}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(TailoredDetailSerializer(version).data, status=status.HTTP_201_CREATED)


class TailoredDetailView(APIView):
    def get(self, request, version_id):
        return Response(TailoredDetailSerializer(get_object_or_404(_versions(request), pk=version_id)).data)

    def patch(self, request, version_id):
        version = get_object_or_404(_versions(request), pk=version_id)
        serializer = ContentUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.update_content(version, serializer.validated_data["content"])
        return Response(TailoredDetailSerializer(version).data)

    def delete(self, request, version_id):
        services.delete_version(get_object_or_404(_versions(request), pk=version_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class TailoredFinalizeView(APIView):
    def post(self, request, version_id):
        version = get_object_or_404(_versions(request), pk=version_id)
        FinalizeSerializer(data=request.data).is_valid(raise_exception=True)
        services.finalize(version)
        return Response(TailoredDetailSerializer(_versions(request).get(pk=version_id)).data)


class TailoredCopyView(APIView):
    def post(self, request, version_id):
        version = services.copy_version(get_object_or_404(_versions(request), pk=version_id))
        return Response(TailoredDetailSerializer(version).data, status=status.HTTP_201_CREATED)


class TailoredFileView(APIView):
    def get(self, request, version_id, kind):
        version = get_object_or_404(_versions(request), pk=version_id)
        file = {"docx": version.docx_file, "pdf": version.pdf_file}.get(kind)
        if not file:
            raise Http404("This version has no such file.")
        try:
            stream = file.open("rb")
        except FileNotFoundError as exc:
            raise Http404("The stored file is missing.") from exc
        response = FileResponse(stream, as_attachment=True, filename=services.download_name(version, kind))
        response["Cache-Control"] = "private, no-store"
        return response
