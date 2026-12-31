import logging
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator, validate_email
from django.db import transaction
from django.db.models import F, Max, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.applications.models import Application
from apps.jobs.models import Company, Job
from apps.jobs.normalize import normalize_company
from apps.matching.models import JobMatch
from apps.outreach.models import OutreachEmail
from integrations.contact_discovery import ContactError, EmailOptOut, get_providers

from .models import Contact, ContactSearch

logger = logging.getLogger(__name__)

Status = Contact.VerificationStatus
NOT_SET_UP = (
    "Contact search is not set up. Add a provider's key, such as HUNTER_API_KEY, to .env and restart the backend, "
    "or add a contact yourself."
)

# Job boards, social networks and mailbox services are never an employer's own website here.
_SHARED_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "proton.me",
    "linkedin.com", "facebook.com", "naukri.com", "indeed.com", "himalayas.app", "greenhouse.io", "lever.co",
}  # fmt: skip
_DOMAIN = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


def clean_domain(value):
    """Turn a website address into a domain, or return "" when it is not a company's own site."""
    value = value.strip().lower()
    try:
        host = urlsplit(value if "//" in value else f"//{value}").hostname or ""
    except ValueError:
        return ""
    host = host.rstrip(".").removeprefix("www.")
    shared = any(host == name or host.endswith(f".{name}") for name in _SHARED_DOMAINS)
    return "" if shared or not _DOMAIN.fullmatch(host) else host


def likely_domain(job):
    """The employer's domain when the application link is on its own site. Shown for confirmation, never saved."""
    return re.sub(r"^(careers?|jobs?|apply)\.(?=.+\.)", "", clean_domain(job.application_url))


def set_domain(user, company, value):
    domain = clean_domain(value)
    if not domain:
        raise ValidationError({"domain": ["Enter the company's own website, such as example.com."]})
    if domain != company.domain:
        company.domain = domain
        company.save(update_fields=["domain", "updated_at"])
        ContactSearch.objects.filter(owner=user, company=company).delete()


def suggest_domains(company):
    def suggest(provider):
        return [
            {"name": item["name"], "domain": domain}
            for item in provider.suggest_domains(company.name)
            if (domain := clean_domain(item["domain"]))
        ]

    return _first_answer(suggest).value or []


def search_contacts(user, company, contact_type, provider_key=""):
    """Look up contacts with one provider, or with each in turn until one finds somebody, and store them.

    Returns the search record and the reasons why any provider was passed over.
    """
    _providers(provider_key)
    if not company.domain:
        raise ValidationError({"domain": ["Confirm the company's website first."]})
    domain = company.domain
    answer = _first_answer(
        lambda provider: [contact for contact in provider.search(domain, contact_type) if _is_email(contact.email)],
        provider_key,
    )
    found = answer.value or []
    now = timezone.now()
    with transaction.atomic():
        for item in found:
            _store(user, company, contact_type, answer.providers[-1].key, item, now)
        search, _ = ContactSearch.objects.update_or_create(
            owner=user,
            company=company,
            contact_type=contact_type,
            defaults={
                "provider": ",".join(provider.key for provider in answer.providers),
                "domain": domain,
                "result_count": len(found),
                "searched_at": now,
            },
        )
    return search, answer.problems


def _store(user, company, contact_type, provider_key, item, now):
    contact, created = Contact.objects.get_or_create(
        owner=user,
        company=company,
        email=item.email,
        defaults={
            "contact_type": contact_type,
            "provider": provider_key,
            "discovered_at": now,
            "name": item.name[:200],
            "designation": item.designation[:200],
            "profile_url": safe_url(item.profile_url, 500),
            "source_url": safe_url(item.source_url, 1000),
            "verification_status": item.status,
            "status_note": item.note[:300],
        },
    )
    if not created:
        # Keep what the user entered; only fill gaps.
        contact.name = contact.name or item.name[:200]
        contact.designation = contact.designation or item.designation[:200]
        contact.profile_url = contact.profile_url or safe_url(item.profile_url, 500)
        _apply_status(contact, item)
        contact.save()


def _apply_status(contact, item):
    """Record a newer check without letting a vague answer replace a clear one."""
    contact.source_url = contact.source_url or safe_url(item.source_url, 1000)
    if contact.bounced_at:  # A real delivery failure outweighs what a provider says.
        return
    clear = {Status.VERIFIED, Status.INVALID}
    if item.status == Status.UNVERIFIED and contact.verification_status in clear | {Status.PUBLIC}:
        return
    if item.status == Status.PUBLIC and contact.verification_status in clear:
        return
    contact.verification_status = item.status
    contact.status_note = item.note[:300]


def with_last_email(contacts, job=None):
    """Add when each contact was last emailed from this app, and the email to follow up, for `job` if given."""
    sent = OutreachEmail.objects.filter(contact=OuterRef("pk"), status="sent", recipient_email=OuterRef("email"))
    if job:
        sent = sent.filter(job=job)
    return contacts.annotate(
        last_emailed_at=Max("outreach_emails__sent_at", filter=Q(outreach_emails__status="sent")),
        last_email_id=Subquery(sent.order_by("-sent_at").values("pk")[:1]),
    )


def directory(user):
    """Companies with saved contacts, each with its contacts and the jobs an email could be about."""
    contacts = with_last_email(Contact.objects.filter(owner=user)).select_related("company").order_by("name", "email")
    companies = {}
    for contact in contacts:
        entry = companies.setdefault(contact.company_id, {"company": contact.company, "contacts": [], "jobs": []})
        entry["contacts"].append(contact)

    application = Application.objects.filter(owner=user, job=OuterRef("pk"))
    best = JobMatch.objects.filter(owner=user, job=OuterRef("pk"), is_recommended=True)
    jobs = (
        Job.objects.filter(company_id__in=companies)
        .annotate(
            application_status=Subquery(application.values("status")[:1]), best_score=Subquery(best.values("score")[:1])
        )
        .filter(Q(is_active=True) | Q(application_status__isnull=False))
        .order_by(F("best_score").desc(nulls_last=True), "title")
        .defer("description")
    )
    # Jobs the user already tracks come first.
    for job in sorted(jobs, key=lambda job: job.application_status is None):
        companies[job.company_id]["jobs"].append(job)
    return sorted(companies.values(), key=lambda entry: entry["company"].name.lower())


@transaction.atomic
def add_to_directory(user, company_name, values):
    """Save a contact by company name, for companies with or without collected jobs."""
    company, _ = Company.objects.get_or_create(
        normalized_name=normalize_company(company_name), defaults={"name": company_name}
    )
    return add_contact(user, company, values)


def add_contact(user, company, values):
    """Save a contact the user found. Only an address with a page that shows it counts as public."""
    email = values["email"].lower()
    if email and Contact.objects.filter(owner=user, company=company, email=email).exists():
        raise ValidationError({"email": ["This email is already saved for this company."]})
    if not email:
        status, note = Status.NOT_FOUND, "No email added."
    elif values["source_url"]:
        status, note = Status.PUBLIC, "You added this with the page that publishes it."
    else:
        status, note = Status.UNVERIFIED, "You added this without a source."
    return Contact.objects.create(
        owner=user,
        company=company,
        provider="manual",
        discovered_at=timezone.now(),
        verification_status=status,
        status_note=note,
        **(values | {"email": email}),
    )


def verify_contact(contact):
    """Check the address again. Deletes the contact if the person has opted out of processing."""
    if not contact.email:
        raise ValidationError({"email": ["This contact has no email to check."]})
    if contact.bounced_at:
        raise ValidationError({"email": ["An email to this address bounced. Undo that first to check it again."]})
    try:
        item = _first_answer(lambda provider: provider.verify(contact.email), verifying=True).value
    except EmailOptOut as exc:
        contact.delete()
        raise ContactError(f"{exc} The contact has been deleted.") from exc
    # This check was made on request, so it also replaces an older "verified" or "invalid".
    if item.status == Status.UNVERIFIED and contact.verification_status == Status.PUBLIC:
        item.status = Status.PUBLIC
        item.note = f"Published on a web page. {item.note}"
    contact.source_url = contact.source_url or safe_url(item.source_url, 1000)
    contact.verification_status, contact.status_note = item.status, item.note[:300]
    contact.save()
    return contact


def set_bounced(contact, bounced):
    """Record that an email to this address came back, or undo that."""
    if bounced:
        if not contact.email:
            raise ValidationError({"email": ["This contact has no email."]})
        contact.bounced_at = timezone.now()
        contact.verification_status, contact.status_note = Status.INVALID, "You reported that an email to this address bounced."
    elif contact.bounced_at:
        contact.bounced_at = None
        contact.verification_status, contact.status_note = Status.UNVERIFIED, "You undid a bounce report."
    contact.save()
    return contact


def find_email(contact):
    """Look for the email of a person the user already knows by name."""
    _providers()
    if contact.email:
        raise ValidationError({"email": ["This contact already has an email."]})
    if len(contact.name.split()) < 2:
        raise ValidationError({"name": ["A first and last name are needed."]})
    if not contact.company.domain:
        raise ValidationError({"domain": ["Confirm the company's website first."]})
    try:
        answer = _first_answer(lambda provider: _find_email(provider, contact))
    except EmailOptOut as exc:
        contact.delete()
        raise ContactError(f"{exc} The contact has been deleted.") from exc
    item = answer.value
    if item is None:
        names = ", ".join(provider.label for provider in answer.providers)
        contact.status_note = f"No email found for this person by {names}."
    elif Contact.objects.filter(owner=contact.owner, company=contact.company, email=item.email).exists():
        raise ValidationError({"email": [f"{item.email} is already saved as another contact."]})
    else:
        contact.email = item.email
        contact.designation = contact.designation or item.designation[:200]
        contact.profile_url = contact.profile_url or safe_url(item.profile_url, 500)
        contact.source_url = contact.source_url or safe_url(item.source_url, 1000)
        contact.verification_status, contact.status_note = item.status, item.note[:300]
    contact.save()
    return contact


_HIRING = re.compile(r"\b(recruit\w*|talent|hiring|acquisition|sourcer)\b", re.I)
_HR = re.compile(r"\b(hr|human resources|people)\b", re.I)
_ENGINEER = re.compile(r"\b(engineer\w*|developer|sde|programmer|architect)\b", re.I)
_EXECUTIVE = re.compile(r"\b(chief|c[etio]o|vp|vice president|president|founder|head|director)\b", re.I)
_STATUS_ORDER = [Status.VERIFIED, Status.PUBLIC, Status.UNVERIFIED, Status.NOT_FOUND, Status.INVALID]


def rank_contacts(contacts, job):
    """Usable addresses first, then the people closest to this job."""
    title_words = set(re.findall(r"[a-z]{3,}", job.title.lower())) - {"senior", "junior", "lead", "and", "the"}

    def relevance(contact):
        text = contact.designation
        if contact.contact_type == Contact.ContactType.HR:
            return 2 * bool(_HIRING.search(text)) + bool(_HR.search(text))
        shared = len(title_words & set(re.findall(r"[a-z]{3,}", text.lower())))
        # A peer is likelier to answer a referral request than an executive.
        return shared + 2 * bool(_ENGINEER.search(text)) - 3 * bool(_EXECUTIVE.search(text))

    return sorted(contacts, key=lambda c: (_STATUS_ORDER.index(c.verification_status), -relevance(c), c.name.lower()))


def safe_url(value, max_length):
    """Links from outside are shown in the page, so keep only ordinary web addresses."""
    value = value or ""
    try:
        URLValidator(schemes=["http", "https"])(value)
    except DjangoValidationError:
        return ""
    return value if len(value) <= max_length else ""


def _is_email(value):
    try:
        validate_email(value)
    except DjangoValidationError:
        return False
    return len(value) <= 254


def _find_email(provider, contact):
    item = provider.find_email(contact.name, contact.company.domain)
    return item if item and _is_email(item.email) else None


@dataclass
class Answer:
    value: object
    # Those that answered. When something was found, the last one found it.
    providers: list
    problems: list[str]


def _first_answer(ask, provider_key="", verifying=False):
    """Ask each provider until one finds something. Raises ContactError only when none could answer.

    An opt-out stops the lookup: another provider must not be used to get around it.
    """
    answered, problems = [], []
    providers = _providers(provider_key)
    if verifying:
        providers = [provider for provider in providers if provider.can_verify]
        if not providers:
            raise ContactError("None of your providers can check addresses. Add a Hunter or Skrapp key to .env.")
    for provider in providers:
        try:
            value = ask(provider)
        except EmailOptOut:
            raise
        except ContactError as exc:
            problems.append(str(exc))
            continue
        answered.append(provider)
        if value:
            return Answer(value, answered, problems)
    if not answered:
        raise ContactError(" ".join(problems))
    return Answer(None, answered, problems)


def _providers(key=""):
    """The providers to ask, in order, or only the chosen one."""
    providers = get_providers()
    if not providers:
        raise ContactError(NOT_SET_UP)
    if key:
        providers = [provider for provider in providers if provider.key == key]
        if not providers:
            raise ValidationError({"provider": ["This provider is not set up."]})
    return providers
