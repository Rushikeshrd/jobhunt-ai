from django.conf import settings

from .base import ContactError, ContactProvider, EmailOptOut, FoundContact
from .hunter import HunterProvider

PROVIDERS = {"hunter": HunterProvider}

__all__ = ["ContactError", "ContactProvider", "EmailOptOut", "FoundContact", "get_provider"]


def get_provider():
    """The configured provider, or None when no key is set."""
    key = settings.CONTACT_PROVIDERS.get(settings.CONTACT_PROVIDER, {}).get("api_key")
    if settings.CONTACT_PROVIDER not in PROVIDERS or not key:
        return None
    return PROVIDERS[settings.CONTACT_PROVIDER](key)
