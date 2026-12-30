"""Groq chat completions with strict structured outputs.

https://console.groq.com/docs/structured-outputs
"""

import json
import logging

import requests

from .base import AIError, AIProvider

logger = logging.getLogger(__name__)

URL = "https://api.groq.com/openai/v1/chat/completions"
TIMEOUT = (5, 90)


class GroqProvider(AIProvider):
    label = "Groq"

    def generate_json(self, *, system, user, schema, max_tokens):
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "result", "strict": True, "schema": schema},
            },
            "max_completion_tokens": max_tokens,
            "temperature": 0.3,
        }
        if self.model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"  # Reasoning uses up the per-minute token limit.
        try:
            response = requests.post(
                URL,
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}", "User-Agent": "resume-assistant/1.0"},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            raise AIError("Groq took too long to respond. Try again.") from exc
        except requests.RequestException as exc:
            raise AIError("Could not connect to Groq.") from exc

        if response.status_code != 200:
            raise AIError(self._error_message(response))
        try:
            choice = response.json()["choices"][0]
            if choice.get("finish_reason") == "length":
                raise AIError("Groq's answer was cut off. Try again.")
            result = json.loads(choice["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIError("Groq returned an unexpected answer. Try again.") from exc
        if not isinstance(result, dict):
            raise AIError("Groq returned an unexpected answer. Try again.")
        return result

    def _error_message(self, response):
        try:
            code = response.json()["error"].get("code")
        except (ValueError, KeyError, TypeError, AttributeError):
            code = None
        # The body can repeat resume text, so only the status and code are logged.
        logger.warning("Groq returned HTTP %s (%s)", response.status_code, code)
        if response.status_code in (401, 403):
            return "Groq rejected the API key. Check GROQ_API_KEY in .env, then restart the backend."
        if response.status_code == 404:
            return f'Groq does not offer the model "{self.model}". Check GROQ_MODEL in .env.'
        if response.status_code == 413:
            return "This job and resume are too long for your Groq plan's limit."
        if response.status_code == 429:
            wait = response.headers.get("retry-after", "")
            return f"Groq's usage limit was reached. Try again in {wait} seconds." if wait.isdigit() else (
                "Groq's usage limit was reached. Try again later."
            )
        return f"Groq returned an error (HTTP {response.status_code}). Try again later."
