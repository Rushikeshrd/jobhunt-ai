import logging
import re
from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formataddr

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.applications.models import Application
from apps.applications.services import set_status
from apps.contacts.models import Contact
from apps.matching.models import JobMatch
from apps.profiles.models import User
from apps.resumes.models import Resume, TailoredResumeVersion
from apps.resumes.tailoring.services import download_name
from integrations.ai import AIError, get_provider
from integrations.gmail import DeliveryUnknown, GmailAuthError, GmailError

from . import gmail, writing
from .models import OutreachEmail

logger = logging.getLogger(__name__)

Status = OutreachEmail.Status
UNSENT = (Status.DRAFT, Status.FAILED)
FOLLOW_UP_AFTER_DAYS = 4
MAX_POLITE_FOLLOW_UPS = 2
STUCK_AFTER = timedelta(minutes=5)
MIME_TYPES = {
    "pdf": ("application", "pdf"),
    "docx": ("application", "vnd.openxmlformats-officedocument.wordprocessingml.document"),
}
UNKNOWN = "The connection failed while sending, so this email may have been sent. Check your Gmail Sent folder before trying again."


class Conflict(APIException):
    status_code = 409
    default_detail = "This email has changed. Reload it and check it again."


def create_draft(user, job, contact):
    """Return a draft for this job and contact, reusing one that has not been sent."""
    if contact.company_id != job.company_id:
        raise ValidationError({"contact": ["This contact works at another company."]})
    _require_sendable(contact)
    kind = writing.kind_for(contact)
    existing = OutreachEmail.objects.filter(owner=user, job=job, contact=contact, kind=kind, follows=None, status__in=UNSENT).first()
    if existing:
        return existing, False
    tailored, resume = recommended_attachment(user, job)
    content = tailored.content if tailored else resume.parsed_data if resume and resume.reviewed_at else None
    applied = Application.objects.filter(owner=user, job=job, applied_at__isnull=False).exists()
    email = OutreachEmail(
        owner=user,
        job=job,
        contact=contact,
        kind=kind,
        recipient_name=contact.name,
        recipient_email=contact.email,
        subject=writing.subject_for(user, job, kind, applied),
        body=writing.template_body(user, job, contact, kind, content, applied),
    )
    _attach(email, tailored, resume)
    email.save()
    return email, True


def create_follow_up(email):
    """Return a draft that follows up a sent email, reusing one that has not been sent."""
    if email.status != Status.SENT:
        raise Conflict("Only a sent email can be followed up.")
    first = email.follows or email
    if first.contact is None:
        raise ValidationError({"contact": ["This contact has been deleted."]})
    _require_sendable(first.contact)
    if first.contact.email != first.recipient_email:
        raise ValidationError({"contact": ["The contact's address has changed since then. Write a new email instead."]})
    with transaction.atomic():
        OutreachEmail.objects.select_for_update().get(pk=first.pk)  # Two clicks must not make two drafts.
        existing = first.follow_ups.filter(status__in=(*UNSENT, Status.SENDING)).first()
        if existing:
            return existing, False
        subject, body = writing.follow_up_text(first)
        draft = OutreachEmail(
            owner=first.owner,
            job=first.job,
            contact=first.contact,
            follows=first,
            kind=first.kind,
            recipient_name=first.recipient_name,
            recipient_email=first.recipient_email,
            subject=subject,
            body=body,
        )
        if first.tailored_resume or first.resume:
            _attach(draft, first.tailored_resume, first.resume)
        draft.save()
    return draft, True


def follow_up_warnings(email):
    """Reasons to wait, for a follow-up that has not been sent."""
    warnings = []
    sent = [email.follows.sent_at, *email.follows.follow_ups.filter(status=Status.SENT).values_list("sent_at", flat=True)]
    days = (timezone.now() - max(sent)).days
    if days < FOLLOW_UP_AFTER_DAYS:
        when = "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"
        warnings.append(f"You last wrote to them {when}. It is usual to wait {FOLLOW_UP_AFTER_DAYS} days or more.")
    if len(sent) > MAX_POLITE_FOLLOW_UPS:
        warnings.append(f"You have already followed up {len(sent) - 1} times. Writing to another contact may help more.")
    if not email.job.is_active:
        warnings.append("This job is no longer listed, so it may be closed.")
    return warnings


def recommended_attachment(user, job):
    """(tailored version, original resume): the latest finished version, or else the best match."""
    tailored = (
        TailoredResumeVersion.objects.filter(owner=user, job=job, status=TailoredResumeVersion.Status.FINAL)
        .select_related("job__company")
        .order_by("-version_number")
        .first()
    )
    if tailored:
        return tailored, None
    best = JobMatch.objects.filter(owner=user, job=job, is_recommended=True).select_related("resume").first()
    return None, best.resume if best else None


def attachment_options(record):
    """Resumes that fit an email or application: finished versions for its job, then originals."""
    tailored = TailoredResumeVersion.objects.filter(
        owner=record.owner, job=record.job, status=TailoredResumeVersion.Status.FINAL
    ).order_by("-version_number")
    options = [
        {"type": "tailored", "id": str(v.pk), "label": f"Tailored for this job, version {v.version_number} (PDF)"}
        for v in tailored
    ]
    return options + [
        {"type": "original", "id": str(r.pk), "label": f"{r.title} (original {r.file_type.upper()})"}
        for r in Resume.objects.filter(owner=record.owner)
    ]


def choose_resume(record, chosen, field):
    """Turn {"type", "id"} into (tailored version, original resume), checking it belongs to the record."""
    if not chosen:
        return None, None
    if chosen["type"] == "tailored":
        found = TailoredResumeVersion.objects.filter(
            owner=record.owner, job=record.job, status=TailoredResumeVersion.Status.FINAL, pk=chosen["id"]
        ).first()
    else:
        found = Resume.objects.filter(owner=record.owner, pk=chosen["id"]).first()
    if found is None:
        raise ValidationError({field: ["This resume is not available."]})
    return (found, None) if chosen["type"] == "tailored" else (None, found)


def _attach(email, tailored, resume):
    email.tailored_resume, email.resume = tailored, resume
    if tailored:
        email.attachment_filename = download_name(tailored, "pdf")
    else:
        email.attachment_filename = resume.original_filename if resume else ""


def update_draft(email, values):
    with transaction.atomic():
        email = _lock(email)
        _require_unsent(email)
        email.subject = values.get("subject", email.subject)
        email.body = values.get("body", email.body)
        if "attachment" in values:
            _attach(email, *choose_resume(email, values["attachment"], "attachment"))
        email.save()
    return email


def attached_content(email):
    """Structured details of the attached resume, if the user has reviewed them."""
    if email.tailored_resume:
        return email.tailored_resume.content
    if email.resume and email.resume.reviewed_at:
        return email.resume.parsed_data
    return None


def suggest_body(email):
    """An AI version of the text. It is returned for review and not saved."""
    _require_unsent(email)
    if email.follows_id:
        raise Conflict("Writing with AI is only for first emails.")
    provider = get_provider()
    if provider is None:
        raise AIError("AI is not set up. Add GROQ_API_KEY to .env and restart the backend.")
    content = attached_content(email)
    if content is None:
        raise ValidationError({"attachment": ["Attach a reviewed resume first. The AI may only use facts from it."]})
    if email.contact is None:
        raise ValidationError({"contact": ["This contact has been deleted."]})
    body, problems = writing.ai_body(email.owner, email.job, email.contact, email.kind, content, provider)
    if problems:
        raise AIError(f"The AI's text was not used because it {'; '.join(problems)}. Try again, or edit the text yourself.")
    return body


def send(email, approved_version):
    """Send one email that the user has just approved. `approved_version` is the updated_at they saw."""
    now = timezone.now()
    with transaction.atomic():
        # Lock the user so two requests cannot both pass the daily limit.
        User.objects.select_for_update().get(pk=email.owner_id)
        email = _lock(email)
        _require_unsent(email)
        if email.updated_at != approved_version:
            raise Conflict()
        _check_ready(email, now)
        message_file = _read_attachment(email)
        email.status, email.approved_at, email.error_message = Status.SENDING, now, ""
        email.save()

    # From here the row says "sending", so a second click is refused while Gmail is contacted.
    handed_over = False
    try:
        client, account, token = gmail.get_access(email.owner)
        message = build_message(email, account.email, message_file)
        # Gmail names a conversation after its first message.
        thread_id = email.follows.gmail_message_id if email.follows else ""
        if thread_id:
            _reply_to(message, client, account, token, thread_id)
        handed_over = True
        try:
            email.gmail_message_id = client.send(token, message, thread_id)
        except GmailAuthError:
            gmail.mark_expired(account)
            raise
    except GmailError as exc:
        return _fail(email, str(exc))
    except DeliveryUnknown:
        logger.warning("Outcome unknown for outreach email %s", email.pk)
        return _fail(email, UNKNOWN)
    except Exception:
        logger.exception("Sending outreach email %s failed", email.pk)
        return _fail(email, UNKNOWN if handed_over else "Something went wrong and the email was not sent. See the server log.")

    email.status, email.sent_at = Status.SENT, timezone.now()
    email.save()
    try:
        _record_on_application(email)
    except Exception:  # The email is already sent, which must not be reported as a failure.
        logger.exception("Could not update the application for outreach email %s", email.pk)
    return email


def _reply_to(message, client, account, token, original_id):
    """Let the recipient's mail program group the emails too. Needs permission to read, so it is optional."""
    if not account.can_read:
        return
    try:
        reference = client.message_id_header(token, original_id)
    except GmailError:
        logger.warning("Could not look up the first email of a conversation")
        return
    if reference and not re.search(r"\s", reference):
        message["In-Reply-To"] = message["References"] = reference


def _fail(email, message):
    email.status, email.error_message = Status.FAILED, message
    email.save()
    return email


def _check_ready(email, now):
    if email.contact is None:
        raise ValidationError({"contact": ["This contact has been deleted, so the email cannot be sent."]})
    _require_sendable(email.contact)
    if email.contact.email != email.recipient_email:
        raise ValidationError({"contact": ["The contact's address has changed. Delete this draft and write a new one."]})
    if writing.PLACEHOLDER.search(f"{email.subject}\n{email.body}"):
        raise ValidationError({"body": ["Replace the placeholder text in brackets first."]})
    if email.attachment_filename and not (email.resume or email.tailored_resume):
        raise ValidationError({"attachment": ["The attached resume was deleted. Choose another."]})
    recent = OutreachEmail.objects.filter(owner=email.owner, approved_at__gte=now - timedelta(days=1)).exclude(pk=email.pk)
    if recent.exclude(status=Status.DRAFT).count() >= settings.OUTREACH_DAILY_LIMIT:
        raise ValidationError({"limit": [f"You have reached {settings.OUTREACH_DAILY_LIMIT} emails in 24 hours. Try again later."]})


def _read_attachment(email):
    if not email.attachment_filename:
        return None
    file = email.tailored_resume.pdf_file if email.tailored_resume else email.resume.file
    kind = "pdf" if email.tailored_resume else email.resume.file_type
    try:
        with file.open("rb") as stream:
            return stream.read(), kind
    except (FileNotFoundError, ValueError) as exc:
        raise ValidationError({"attachment": ["The stored resume file is missing. Choose another."]}) from exc


def build_message(email, sender, file):
    message = EmailMessage(policy=SMTP)
    message["From"] = formataddr((email.owner.profile.full_name, sender))
    message["To"] = formataddr((email.recipient_name, email.recipient_email))
    message["Subject"] = email.subject
    message.set_content(email.body)
    if file:
        data, kind = file
        maintype, subtype = MIME_TYPES[kind]
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=email.attachment_filename)
    return message


def _record_on_application(email):
    """Move a job forward to "contacted", but never back from Applied or later."""
    target = Application.Status.HR_CONTACTED if email.kind == "hr" else Application.Status.REFERRAL_REQUESTED
    with transaction.atomic():
        application = Application.objects.filter(owner=email.owner, job=email.job).first()
        if application is None or application.status == Application.Status.SAVED:
            application = set_status(email.owner, email.job, target)
        application.contact = email.contact
        application.save(update_fields=["contact", "updated_at"])
        email.application = application
        email.save(update_fields=["application", "updated_at"])


def release_stuck(user):
    """If the server stopped while sending, the outcome is unknown. Say so instead of waiting forever."""
    OutreachEmail.objects.filter(owner=user, status=Status.SENDING, updated_at__lt=timezone.now() - STUCK_AFTER).update(
        status=Status.FAILED, error_message=UNKNOWN, updated_at=timezone.now()
    )


def delete_draft(email):
    with transaction.atomic():
        email = _lock(email)
        _require_unsent(email)
        email.delete()


def _lock(email):
    return (
        OutreachEmail.objects.select_for_update(of=("self",))
        .select_related("owner__profile", "owner__preferences", "job__company", "contact", "follows", "resume", "tailored_resume__job__company")
        .get(pk=email.pk)
    )


def _require_unsent(email):
    if email.status not in UNSENT:
        raise Conflict("This email has already been sent or is being sent.")


def _require_sendable(contact):
    if not contact.can_email:
        raise ValidationError({"contact": ["This contact has no email, or the address is known not to work."]})
