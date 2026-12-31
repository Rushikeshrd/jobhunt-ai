"""Connecting a Gmail account and keeping its token encrypted."""

import base64
import secrets
from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from integrations.gmail import DeliveryUnknown, GmailAuthError, GmailError, get_client

from .models import GmailAccount

ATTEMPT_LIFETIME = timedelta(minutes=10)
NOT_SET_UP = "Gmail is not set up. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env and restart the backend."
RECONNECT = "Gmail access has expired or was removed. Connect Gmail again in Settings."


def _cipher():
    # A key of its own, so the token's encryption is separate from Django's other uses of the secret.
    kdf = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"gmail-refresh-token")
    return Fernet(base64.urlsafe_b64encode(kdf.derive(settings.SECRET_KEY.encode())))


def require_client():
    client = get_client()
    if client is None:
        raise GmailError(NOT_SET_UP)
    return client


def status(user):
    account = GmailAccount.objects.filter(owner=user).first()
    return {
        "configured": get_client() is not None,
        "connected": bool(account and account.encrypted_token and not account.needs_reconnect),
        "needs_reconnect": bool(account and account.needs_reconnect),
        "email": account.email if account else "",
        "can_read": bool(account and account.can_read),
    }


def start_connection(user, read=False):
    """`read` also asks to read mail, for job alerts. Reconnecting asks again for what was allowed before.

    Return Google's sign-in address. The state is random, short-lived and used once."""
    client = require_client()
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    account, _ = GmailAccount.objects.update_or_create(
        owner=user, defaults={"pending_state": state, "pending_verifier": verifier, "pending_since": timezone.now()}
    )
    return client.authorization_url(state, verifier, read=read or account.can_read)


def finish_connection(user, state, code):
    client = require_client()
    with transaction.atomic():
        account = GmailAccount.objects.select_for_update().filter(owner=user).first()
        valid = (
            account
            and account.pending_state
            and constant_time_compare(account.pending_state, state)
            and account.pending_since > timezone.now() - ATTEMPT_LIFETIME
        )
        if not valid:
            raise GmailError("This sign-in link has expired. Connect again.")
        verifier = account.pending_verifier
        account.pending_state = account.pending_verifier = ""
        account.save()
    if not code:
        return None  # The user pressed Cancel at Google.
    grant = client.exchange_code(code, verifier)
    account.email = grant.email
    account.encrypted_token = _cipher().encrypt(grant.refresh_token.encode()).decode()
    account.needs_reconnect = False
    account.can_read = grant.can_read
    account.save()
    return account


def disconnect(user):
    """Delete the stored token. Returns whether Google also confirmed removing access."""
    account = GmailAccount.objects.filter(owner=user).first()
    if account is None:
        return True
    revoked = True
    if account.encrypted_token and (client := get_client()):
        try:
            revoked = client.revoke(_token(account))
        except GmailAuthError:
            revoked = False
    account.delete()
    return revoked


def get_access(user):
    """Return (client, account, access token), or raise GmailError."""
    client = require_client()
    account = GmailAccount.objects.filter(owner=user).first()
    if account is None or not account.encrypted_token:
        raise GmailError("Connect your Gmail account in Settings first.")
    if account.needs_reconnect:
        raise GmailAuthError(RECONNECT)
    try:
        return client, account, client.access_token(_token(account))
    except GmailAuthError:
        mark_expired(account)
        raise


def send_test(user):
    """Send a fixed message from the connected account to itself. Returns the address."""
    client, account, token = get_access(user)
    message = EmailMessage(policy=SMTP)
    message["From"] = message["To"] = account.email
    message["Subject"] = "JobHunt AI test email"
    message.set_content("Sending through Gmail works. You asked for this test in Settings.")
    try:
        client.send(token, message)
    except GmailAuthError:
        mark_expired(account)
        raise
    except DeliveryUnknown as exc:
        raise GmailError("The connection failed, so the test may or may not have been sent. Check your inbox.") from exc
    return account.email


def mark_expired(account):
    GmailAccount.objects.filter(pk=account.pk).update(needs_reconnect=True)


def _token(account):
    try:
        return _cipher().decrypt(account.encrypted_token.encode()).decode()
    except InvalidToken as exc:  # DJANGO_SECRET_KEY was changed.
        raise GmailAuthError(RECONNECT) from exc
