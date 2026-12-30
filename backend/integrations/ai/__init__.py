from django.conf import settings

from .base import AIError, AIProvider
from .groq import GroqProvider

PROVIDERS = {"groq": GroqProvider}

__all__ = ["AIError", "AIProvider", "get_provider"]


def get_provider():
    """The configured provider, or None when no key is set."""
    config = settings.AI_PROVIDERS.get(settings.AI_PROVIDER)
    if settings.AI_PROVIDER not in PROVIDERS or not config or not config["api_key"]:
        return None
    return PROVIDERS[settings.AI_PROVIDER](**config)
