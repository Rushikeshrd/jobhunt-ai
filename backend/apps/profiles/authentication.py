from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import PermissionDenied

from .services import get_local_user

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class LocalUserAuthentication(BaseAuthentication):
    """Treat every request as the local user. Replace this class to add real login."""

    def authenticate(self, request):
        if not settings.LOCAL_SINGLE_USER_MODE:
            return None

        # Without login there is no CSRF token, so stop other websites from changing data.
        origin = request.headers.get("Origin")
        if request.method not in SAFE_METHODS and origin and origin not in settings.TRUSTED_ORIGINS:
            raise PermissionDenied("Request origin is not trusted.")
        return get_local_user(), None
