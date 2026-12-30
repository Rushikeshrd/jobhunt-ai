import logging

from django.db import DatabaseError, connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import dashboard_summary

logger = logging.getLogger(__name__)


class HealthView(APIView):
    # No authentication: the local-user lookup itself needs the database.
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except DatabaseError:
            logger.exception("Health check could not reach the database")
            return Response({"status": "error", "database": "unavailable"}, status=503)
        return Response({"status": "ok", "database": "connected"})


class DashboardSummaryView(APIView):
    def get(self, request):
        return Response(dashboard_summary(request.user))
