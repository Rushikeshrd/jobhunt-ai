import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.profiles.models import User
from apps.resumes.models import Resume

from .factories import make_resume
from .resume_files import make_docx, make_pdf, single_column_pdf


class ResumeApiTests(APITestCase):
    url = "/api/resumes/"

    def setUp(self):
        self.media = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        overrides = override_settings(
            MEDIA_ROOT=self.media, LOCAL_SINGLE_USER_MODE=True, TRUSTED_ORIGINS=["http://localhost:5173"]
        )
        overrides.enable()
        self.addCleanup(overrides.disable)

    def upload(self, content=None, name="cv.pdf", **fields):
        file = SimpleUploadedFile(name, single_column_pdf() if content is None else content)
        return self.client.post(self.url, {"file": file, **fields}, format="multipart")

    def stored_files(self):
        return [p for p in self.media.rglob("*") if p.is_file()]

    def assertFileError(self, response, text):
        self.assertEqual(response.status_code, 400)
        self.assertIn(text, response.json()["error"]["details"]["file"][0])

    def test_upload_parse_and_list(self):
        response = self.upload(title="Backend CV", category="backend")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["parsed_data"]["skills"][0], "Python")
        self.assertIsNone(response.json()["reviewed_at"])
        self.assertEqual(self.upload(make_docx(), "other.docx").status_code, 201)
        rows = self.client.get(self.url).json()
        self.assertEqual({r["title"] for r in rows}, {"Backend CV", "other"})
        self.assertNotIn("raw_text", rows[0])

    def test_stored_name_ignores_user_filename(self):
        self.assertEqual(self.upload(name="..\\..\\evil name.pdf").status_code, 201)
        (stored,) = self.stored_files()
        self.assertRegex(stored.name, r"^[0-9a-f]{32}\.pdf$")

    def test_rejects_bad_files(self):
        self.assertFileError(self.upload(b"text", "cv.txt"), "PDF or DOCX")
        self.assertFileError(self.upload(b"not a pdf"), "not a valid PDF")
        self.assertFileError(self.upload(b"PK\x03\x04junk", "cv.docx"), "damaged")
        with override_settings(RESUME_MAX_UPLOAD_BYTES=10):
            self.assertFileError(self.upload(), "larger than")
        self.assertEqual(self.stored_files(), [])

    def test_rejects_duplicate(self):
        content = single_column_pdf()
        self.upload(content, title="First")
        self.assertFileError(self.upload(content), 'as "First"')
        self.assertEqual(len(self.stored_files()), 1)

    def test_scanned_pdf_is_kept_with_explanation(self):
        document = pymupdf.open()
        document.new_page()
        body = self.upload(document.tobytes()).json()
        self.assertEqual(body["parse_status"], "failed")
        self.assertIn("scanned", body["parse_error"])

    def test_parser_crash_keeps_file_and_text(self):
        with patch("apps.resumes.services.parse_resume", side_effect=RuntimeError):
            body = self.upload().json()
        self.assertEqual(body["parse_status"], "failed")
        self.assertIn("Asha Example", body["raw_text"])

    def test_correction_marks_reviewed_but_rename_does_not(self):
        resume = self.upload().json()
        url = f"{self.url}{resume['id']}/"
        renamed = self.client.patch(url, {"title": "New"}, format="json").json()
        self.assertEqual((renamed["title"], renamed["reviewed_at"]), ("New", None))
        data = resume["parsed_data"] | {"skills": ["Go", " "]}
        saved = self.client.patch(url, {"parsed_data": data}, format="json").json()
        self.assertEqual(saved["parsed_data"]["skills"], ["Go"])
        self.assertIsNotNone(saved["reviewed_at"])
        self.assertEqual(saved["parsed_data"]["experience"], resume["parsed_data"]["experience"])

    def test_rejects_malformed_parsed_data(self):
        resume = self.upload().json()
        for bad in ({"skills": "Python"}, [], {"skills": []}):
            response = self.client.patch(f"{self.url}{resume['id']}/", {"parsed_data": bad}, format="json")
            self.assertEqual(response.status_code, 400, bad)

    def test_replace_reparses_and_removes_old_file(self):
        resume = self.upload(title="Kept title").json()
        file = SimpleUploadedFile("new.docx", make_docx())
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.put(f"{self.url}{resume['id']}/file/", {"file": file}, format="multipart")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body["title"], body["file_type"], body["reviewed_at"]), ("Kept title", "docx", None))
        self.assertEqual([p.suffix for p in self.stored_files()], [".docx"])

    def test_failed_replace_keeps_original(self):
        resume = self.upload().json()
        file = SimpleUploadedFile("new.pdf", b"broken")
        response = self.client.put(f"{self.url}{resume['id']}/file/", {"file": file}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Resume.objects.get().original_filename, "cv.pdf")
        self.assertEqual(len(self.stored_files()), 1)

    def test_download_and_delete(self):
        content = make_docx()
        resume = self.upload(content, "My CV.docx").json()
        response = self.client.get(f"{self.url}{resume['id']}/file/")
        self.assertEqual(b"".join(response.streaming_content), content)
        self.assertIn('attachment; filename="My CV.docx"', response["Content-Disposition"])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f"{self.url}{resume['id']}/").status_code, 204)
        self.assertEqual(self.stored_files(), [])

    def test_other_users_resume_is_hidden(self):
        other = make_resume(User.objects.create(username="other"))
        for path in (f"{self.url}{other.pk}/", f"{self.url}{other.pk}/file/"):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.delete(f"{self.url}{other.pk}/").status_code, 404)
        self.assertEqual(self.client.get(self.url).json(), [])

    def test_untrusted_origin_cannot_upload(self):
        file = SimpleUploadedFile("cv.pdf", make_pdf([[(50, "x")]]))
        response = self.client.post(self.url, {"file": file}, format="multipart", HTTP_ORIGIN="https://evil.example")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Resume.objects.exists())
