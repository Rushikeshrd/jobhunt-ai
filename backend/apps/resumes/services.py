import hashlib
import logging
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from .models import Resume
from .parsing.extract import InvalidResumeFile, extract
from .parsing.parser import empty_resume, parse_resume

logger = logging.getLogger(__name__)

SIGNATURES = {"pdf": b"%PDF-", "docx": b"PK\x03\x04"}
NO_TEXT_MESSAGE = (
    "No readable text was found. The file may be a scanned image. "
    "Upload a text-based version or enter the details yourself."
)


def _file_error(message):
    return ValidationError({"file": [message]})


def _process_upload(upload):
    """Validate the file and return the model values derived from it."""
    if upload.size > settings.RESUME_MAX_UPLOAD_BYTES:
        limit = settings.RESUME_MAX_UPLOAD_BYTES // (1024 * 1024)
        raise _file_error(f"The file is larger than {limit} MB.")
    file_type = Path(upload.name).suffix.lower().lstrip(".")
    if file_type not in SIGNATURES:
        raise _file_error("Upload a PDF or DOCX file.")
    data = upload.read()
    upload.seek(0)
    # Some valid PDFs have a few bytes before the header.
    if SIGNATURES[file_type] not in data[: 1024 if file_type == "pdf" else 4]:
        raise _file_error(f"This is not a valid {file_type.upper()} file.")
    try:
        extracted = extract(data, file_type)
    except InvalidResumeFile as exc:
        raise _file_error(str(exc)) from exc

    values = {
        "original_filename": upload.name[-255:],
        "file_type": file_type,
        "file_size": upload.size,
        "file_sha256": hashlib.sha256(data).hexdigest(),
        "raw_text": extracted.text,
        "parsed_data": empty_resume(),
        "parse_status": Resume.ParseStatus.FAILED,
        "parse_error": "",
        "reviewed_at": None,
    }
    if not extracted.text.strip():
        return values | {"parse_error": NO_TEXT_MESSAGE}
    try:
        values["parsed_data"] = parse_resume(extracted)
        values["parse_status"] = Resume.ParseStatus.PARSED
    except Exception:
        # The file itself is fine, so keep it and let the user enter details by hand.
        logger.exception("Resume parser failed")
        values["parse_error"] = "The details could not be extracted. Enter them yourself using the extracted text."
    return values


def _save_with_file(resume, upload):
    duplicate = Resume.objects.filter(owner=resume.owner, file_sha256=resume.file_sha256).exclude(pk=resume.pk).first()
    if duplicate:
        raise _file_error(f'You already uploaded this file as "{duplicate.title}".')
    resume.file.save(upload.name, upload, save=False)
    try:
        with transaction.atomic():
            resume.save()
    except Exception as exc:
        resume.file.storage.delete(resume.file.name)
        if isinstance(exc, IntegrityError) and "resume_unique_file_per_owner" in str(exc):
            raise _file_error("You already uploaded this file.") from exc
        raise


def create_resume(owner, upload, title="", category=Resume.Category.OTHER):
    values = _process_upload(upload)
    resume = Resume(owner=owner, title=title or Path(upload.name).stem[:150], category=category, **values)
    _save_with_file(resume, upload)
    return resume


def replace_resume_file(resume, upload):
    """Swap the file and parse it again. The previous parsed details are discarded."""
    old_name = resume.file.name
    for name, value in _process_upload(upload).items():
        setattr(resume, name, value)
    _save_with_file(resume, upload)
    transaction.on_commit(lambda: _delete_file(resume.file.storage, old_name))


def delete_resume(resume):
    storage, name = resume.file.storage, resume.file.name
    with transaction.atomic():
        resume.delete()
        transaction.on_commit(lambda: _delete_file(storage, name))


def _delete_file(storage, name):
    try:
        storage.delete(name)
    except OSError:
        # Windows refuses to delete a file that is still open, for example mid-download.
        logger.exception("Could not delete stored file %s", name)
