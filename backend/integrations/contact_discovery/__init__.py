from django.conf import settings

from .apollo import ApolloProvider
from .base import ContactError, ContactProvider, EmailOptOut, FoundContact
from .hunter import HunterProvider
from .skrapp import SkrappProvider

PROVIDERS = {provider.key: provider for provider in (HunterProvider, ApolloProvider, SkrappProvider)}

__all__ = ["PROVIDERS", "ContactError", "ContactProvider", "EmailOptOut", "FoundContact", "get_providers"]


def get_providers():
    """The providers whose keys are set, in the order they should be tried."""
    providers = []
    for name in dict.fromkeys(settings.CONTACT_PROVIDER_ORDER):
        credentials = settings.CONTACT_PROVIDERS.get(name)
        if name in PROVIDERS and credentials and all(credentials.values()):
            providers.append(PROVIDERS[name](**credentials))
    return providers
