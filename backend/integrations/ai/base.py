class AIError(Exception):
    """The AI provider could not answer. The message is safe to show to the user."""


class AIProvider:
    """To add a provider: subclass this, then list it in PROVIDERS and in settings."""

    label = ""

    def __init__(self, api_key, model):
        self.api_key = api_key
        self.model = model

    def generate_json(self, *, system, user, schema, max_tokens):
        """Return a dict that follows the JSON schema, or raise AIError."""
        raise NotImplementedError
