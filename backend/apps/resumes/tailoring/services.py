import logging
import re

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max
from rest_framework.exceptions import ValidationError

from apps.applications.models import Application
from apps.matching.services import read_job
from apps.profiles.models import User
from integrations.ai import AIError, get_provider

from ..models import TailoredResumeVersion
from .builder import find_locked_changes, improve_wording, reorder
from .documents import render_docx, render_pdf

logger = logging.getLogger(__name__)

Version = TailoredResumeVersion


def create_tailored(user, job, resume, use_ai):
    if resume.reviewed_at is None:
        raise ValidationError({"resume": ["Review this resume and save it before tailoring."]})
    source = resume.parsed_data
    facts = read_job(job)
    content = reorder(source, facts)
    content["contact"]["name"] = content["contact"]["name"] or user.profile.full_name
    content["contact"]["email"] = content["contact"]["email"] or user.profile.email

    changes, generated_by = [], ""
    if use_ai:
        provider = get_provider()
        if provider is None:
            raise AIError("AI is not set up. Add GROQ_API_KEY to .env and restart the backend, or tailor without AI.")
        # No database lock is held here, since the call can take a while.
        content, changes = improve_wording(content, source, facts, provider, user.profile.skills)
        generated_by = f"{provider.label} {provider.model}"
    return _add_version(
        user,
        job=job,
        source_resume=resume,
        source_title=resume.title,
        source_snapshot=source,
        content=content,
        change_summary=changes,
        generated_by=generated_by,
    )


def copy_version(version):
    """Start a new draft from an existing version, keeping the original in the history."""
    return _add_version(
        version.owner,
        job=version.job,
        source_resume=version.source_resume,
        source_title=version.source_title,
        source_snapshot=version.source_snapshot,
        content=version.content,
        change_summary=version.change_summary,
        generated_by=version.generated_by,
    )


def _add_version(user, *, job, **values):
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)  # Two requests must not pick the same number.
        latest = Version.objects.filter(owner=user, job=job).aggregate(latest=Max("version_number"))["latest"]
        return Version.objects.create(owner=user, job=job, version_number=(latest or 0) + 1, **values)


def update_content(version, content):
    _require_draft(version)
    if errors := find_locked_changes(content, version.source_snapshot):
        raise ValidationError({"content": errors})
    version.content = content
    version.save(update_fields=["content", "updated_at"])


def finalize(version):
    """Create the documents and lock this version."""
    docx_bytes, pdf_bytes = render_docx(version.content), render_pdf(version.content)
    saved = []
    try:
        with transaction.atomic():
            version = Version.objects.select_for_update(of=("self",)).get(pk=version.pk)
            _require_draft(version)
            version.docx_file.save("resume.docx", ContentFile(docx_bytes), save=False)
            saved.append(version.docx_file)
            version.pdf_file.save("resume.pdf", ContentFile(pdf_bytes), save=False)
            saved.append(version.pdf_file)
            version.status = Version.Status.FINAL
            version.save()
            # After applying, the tracker must keep showing the resume that was actually used.
            Application.objects.filter(owner=version.owner, job=version.job, applied_at__isnull=True).update(
                tailored_resume=version
            )
    except Exception:
        for file in saved:
            file.storage.delete(file.name)
        raise
    return version


def delete_version(version):
    files = [(file.storage, file.name) for file in (version.docx_file, version.pdf_file) if file]
    with transaction.atomic():
        version.delete()
        transaction.on_commit(lambda: _delete_files(files))


def _delete_files(files):
    for storage, name in files:
        try:
            storage.delete(name)
        except OSError:
            logger.exception("Could not delete stored file %s", name)


def _require_draft(version):
    if version.status != Version.Status.DRAFT:
        raise ValidationError({"status": ["This version is final. Create a new version to change it."]})


def download_name(version, extension):
    parts = [version.content["contact"]["name"], version.job.company.name, version.job.title, f"v{version.version_number}"]
    name = "_".join(re.sub(r"[^\w]+", "_", part).strip("_")[:50] for part in parts if part)
    return f"{name}.{extension}"
