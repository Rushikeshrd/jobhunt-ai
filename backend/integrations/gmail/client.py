"""Google sign-in and sending through the Gmail API.

https://developers.google.com/identity/protocols/oauth2/web-server
https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send
"""

import base64
import hashlib
import json
import logging
from dataclasses import dataclass
from urllib.parse import urlencode

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SEND_URL = "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send"
SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
# Sending only: the app can never read mail. "openid email" tells which account was connected.
SCOPES = f"openid email {SEND_SCOPE}"
TIMEOUT = (5, 30)
SEND_TIMEOUT = (5, 90)


class GmailError(Exception):
    """Nothing was sent. The message is safe to show to the user."""


class GmailAuthError(GmailError):
    """Access was withdrawn or has expired. The user must connect again."""


class DeliveryUnknown(Exception):
    """The connection failed after the email was handed over, so it may have been sent."""


@dataclass
class Grant:
    email: str
    refresh_token: str


def get_client():
    """The client, or None when Google credentials are not set."""
    config = settings.GOOGLE_OAUTH
    return GmailClient(**config) if config["client_id"] and config["client_secret"] else None


class GmailClient:
    def __init__(self, client_id, client_secret, redirect_uri):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

    def authorization_url(self, state, verifier):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return f"{AUTH_URL}?" + urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "scope": SCOPES,
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "offline",
                "prompt": "consent select_account",  # Google returns a refresh token only with consent.
            }
        )

    def exchange_code(self, code, verifier):
        data = self._token(
            grant_type="authorization_code", code=code, code_verifier=verifier, redirect_uri=self.redirect_uri
        )
        if SEND_SCOPE not in data.get("scope", "").split():
            raise GmailError("Permission to send email was not given. Connect again and tick the box to send email.")
        email = _email_from_id_token(data.get("id_token"))
        if not data.get("refresh_token") or not email:
            raise GmailError("Google returned an incomplete answer. Try connecting again.")
        return Grant(email=email, refresh_token=data["refresh_token"])

    def access_token(self, refresh_token):
        token = self._token(grant_type="refresh_token", refresh_token=refresh_token).get("access_token")
        if not token:
            raise GmailError("Google returned an unexpected answer. Try again.")
        return token

    def _token(self, **values):
        try:
            response = requests.post(
                TOKEN_URL,
                data={"client_id": self.client_id, "client_secret": self.client_secret, **values},
                timeout=TIMEOUT,
                allow_redirects=False,
            )
            data = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise GmailError("Could not connect to Google. Try again.") from exc
        if response.status_code == 200 and isinstance(data, dict):
            return data
        code = data.get("error") if isinstance(data, dict) else None
        # The body can describe the account, so only the code is logged.
        logger.warning("Google sign-in returned HTTP %s (%s)", response.status_code, code)
        if code == "invalid_grant":
            raise GmailAuthError("Gmail access has expired or was removed. Connect Gmail again in Settings.")
        if code in ("invalid_client", "unauthorized_client"):
            raise GmailError("Google rejected the client ID or secret. Check them in .env, then restart the backend.")
        raise GmailError("Google sign-in failed. Try again.")

    def revoke(self, refresh_token):
        """Withdraw access at Google. Returns whether Google confirmed it."""
        try:
            response = requests.post(REVOKE_URL, data={"token": refresh_token}, timeout=TIMEOUT, allow_redirects=False)
        except requests.RequestException:
            return False
        return response.status_code in (200, 400)  # 400: the token was already invalid.

    def send(self, access_token, message):
        """Send an email.message.EmailMessage and return Gmail's message ID. Never retries."""
        try:
            response = requests.post(
                SEND_URL,
                params={"uploadType": "media"},
                data=message.as_bytes(),
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "message/rfc822"},
                timeout=SEND_TIMEOUT,
                allow_redirects=False,
            )
        except requests.ConnectTimeout as exc:
            raise GmailError("Could not connect to Gmail. The email was not sent.") from exc
        except requests.RequestException as exc:
            raise DeliveryUnknown from exc

        status = response.status_code
        if status == 200:
            try:
                return str(response.json()["id"])
            except (ValueError, KeyError, TypeError):
                return ""  # Gmail accepted it; only the ID is missing.
        reason = _error_reason(response)
        logger.warning("Gmail returned HTTP %s (%s)", status, reason)
        if status >= 500:
            raise DeliveryUnknown
        if status == 401:
            raise GmailAuthError("Gmail access has expired or was removed. Connect Gmail again in Settings.")
        if reason == "accessNotConfigured":
            raise GmailError("The Gmail API is not enabled in your Google Cloud project.")
        if status == 429 or reason in ("dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"):
            raise GmailError("Gmail's sending limit was reached. Try again later.")
        if status == 403:
            raise GmailAuthError("Gmail did not allow sending. Connect Gmail again in Settings.")
        raise GmailError(f"Gmail did not accept the email (HTTP {status}).")


def _error_reason(response):
    try:
        return response.json()["error"]["errors"][0].get("reason")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def _email_from_id_token(token):
    # Received directly from Google over HTTPS, so Google's docs allow reading it without checking the signature.
    try:
        payload = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["email"]
    except (AttributeError, IndexError, KeyError, ValueError, TypeError):
        return ""
