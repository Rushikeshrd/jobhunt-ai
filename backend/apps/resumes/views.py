from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.matching.services import try_refresh_matches

from .models import Resume
from .serializers import (
    ResumeDetailSerializer,
    ResumeListSerializer,
    ResumeReplaceSerializer,
    ResumeUploadSerializer,
)
from .services import create_resume, delete_resume, replace_resume_file


def _get_resume(request, resume_id):
    return get_object_or_404(Resume, pk=resume_id, owner=request.user)


class ResumeListView(APIView):
    parser_classes = [MultiPartParser]

    def get(self, request):
        resumes = Resume.objects.filter(owner=request.user).defer("raw_text")
        return Response(ResumeListSerializer(resumes, many=True).data)

    def post(self, request):
        serializer = ResumeUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        resume = create_resume(request.user, values["file"], values.get("title", ""), values["category"])
        return Response(ResumeDetailSerializer(resume).data, status=status.HTTP_201_CREATED)


class ResumeDetailView(APIView):
    def get(self, request, resume_id):
        return Response(ResumeDetailSerializer(_get_resume(request, resume_id)).data)

    def patch(self, request, resume_id):
        resume = _get_resume(request, resume_id)
        serializer = ResumeDetailSerializer(resume, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for name, value in serializer.validated_data.items():
            setattr(resume, name, value)
        if "parsed_data" in serializer.validated_data:
            resume.reviewed_at = timezone.now()
        resume.save()
        if "parsed_data" in serializer.validated_data:
            try_refresh_matches(request.user)
        return Response(ResumeDetailSerializer(resume).data)

    def delete(self, request, resume_id):
        delete_resume(_get_resume(request, resume_id))
        try_refresh_matches(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ResumeFileView(APIView):
    """Download the original file, or replace it."""

    parser_classes = [MultiPartParser]

    def get(self, request, resume_id):
        resume = _get_resume(request, resume_id)
        try:
            stream = resume.file.open("rb")
        except FileNotFoundError as exc:
            raise Http404("The stored file is missing.") from exc
        response = FileResponse(stream, as_attachment=True, filename=resume.original_filename)
        response["Cache-Control"] = "private, no-store"
        return response

    def put(self, request, resume_id):
        resume = _get_resume(request, resume_id)
        serializer = ResumeReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        replace_resume_file(resume, serializer.validated_data["file"])
        try_refresh_matches(request.user)  # Unreviewed again, so it leaves matching.
        return Response(ResumeDetailSerializer(resume).data)
