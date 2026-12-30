import pymupdf
from django.test import SimpleTestCase

from apps.resumes.parsing.extract import ExtractedText, InvalidResumeFile, extract
from apps.resumes.parsing.parser import parse_resume

from .resume_files import make_docx, make_pdf, single_column_pdf, two_column_pdf


def parse_lines(*lines):
    return parse_resume(ExtractedText(list(lines)))


class PdfParsingTests(SimpleTestCase):
    maxDiff = None

    def test_single_column(self):
        data = parse_resume(extract(single_column_pdf(), "pdf"))
        self.assertEqual(
            data["contact"],
            {
                "name": "Asha Example",
                "email": "asha@example.com",
                "phone": "+91 98765 43210",
                "location": "Pune, India",
                "links": ["github.com/asha-example"],
            },
        )
        self.assertEqual(data["summary"], "Backend developer with three years of experience in Python services.")
        self.assertEqual(data["skills"], ["Python", "JavaScript", "AWS (EC2, S3)", "Docker"])
        self.assertEqual(
            data["experience"],
            [
                {
                    "title": "Software Engineer",
                    "company": "Acme Systems",
                    "location": "Pune",
                    "start_date": "Jan 2022",
                    "end_date": "Present",
                    "description": [
                        "Built REST APIs in Django that serve internal teams",
                        "Reduced report time by 40%",
                    ],
                },
                {
                    "title": "Developer Intern",
                    "company": "Beta Labs",
                    "location": "Mumbai",
                    "start_date": "Jun 2021",
                    "end_date": "Dec 2021",
                    "description": ["Wrote unit tests"],
                },
            ],
        )
        self.assertEqual(data["projects"][0]["name"], "Expense Tracker")
        self.assertEqual(data["projects"][0]["technologies"], ["React", "Django"])
        self.assertEqual(data["projects"][0]["description"], ["Tracks monthly spending"])
        education = data["education"]
        self.assertEqual(len(education), 1)
        self.assertEqual(education[0]["degree"], "B.Tech in Computer Science")
        self.assertEqual(education[0]["institution"], "Example University")
        self.assertEqual((education[0]["start_date"], education[0]["end_date"]), ("2017", "2021"))
        self.assertEqual(data["certifications"], ["AWS Cloud Practitioner"])

    def test_two_columns_are_not_mixed(self):
        data = parse_resume(extract(two_column_pdf(), "pdf"))
        self.assertEqual(
            data["skills"], ["Python programming", "Django framework", "PostgreSQL database", "Docker containers"]
        )
        self.assertEqual(data["certifications"], ["Scrum Master course"])
        self.assertEqual(data["experience"][0]["company"], "Acme Systems")
        self.assertEqual(data["experience"][0]["description"], ["Built payment services", "Maintained data pipelines"])
        self.assertEqual(data["projects"][0]["name"], "Weather Station")

    def test_unindented_wrapped_list_is_not_the_next_company(self):
        rows = ["EXPERIENCE", "Engineer | Acme | Jan 2022 - Present", "- Stack: Java, Docker,", "Maven, Git",
                "Developer Intern", "Beta Labs | Jan 2021 - Dec 2021", "- Wrote tests"]  # fmt: skip
        jobs = parse_resume(extract(make_pdf([[(50, row)] for row in rows]), "pdf"))["experience"]
        self.assertEqual(jobs[0]["description"], ["Stack: Java, Docker, Maven, Git"])
        self.assertEqual((jobs[1]["title"], jobs[1]["company"]), ("Developer Intern", "Beta Labs"))

    def test_password_protected(self):
        data = make_pdf([[(50, "Hi")]], encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
        with self.assertRaisesMessage(InvalidResumeFile, "password-protected"):
            extract(data, "pdf")


class DocxParsingTests(SimpleTestCase):
    def test_paragraphs_tables_and_lists(self):
        data = parse_resume(extract(make_docx(), "docx"))
        self.assertEqual(data["contact"]["name"], "Asha Example")
        self.assertEqual(data["skills"], ["Python", "Django"])
        job = data["experience"][0]
        self.assertEqual((job["title"], job["company"]), ("Software Engineer", "Acme Systems"))
        self.assertEqual(job["description"], ["Built APIs"])
        self.assertIn("English, Hindi", data["other"])


class HeaderLayoutTests(SimpleTestCase):
    def assertJob(self, lines, title="Software Engineer", company="Acme Systems"):
        jobs = parse_lines("EXPERIENCE", *lines, "• Did work")["experience"]
        self.assertEqual(len(jobs), 1, jobs)
        self.assertEqual((jobs[0]["title"], jobs[0]["company"]), (title, company))
        self.assertEqual(jobs[0]["description"], ["Did work"])

    def test_common_layouts(self):
        self.assertJob(["Software Engineer at Acme Systems (01/2022 - 03/2023)"])
        self.assertJob(["Acme Systems", "Software Engineer", "January 2022 – Present"])
        self.assertJob(["Acme Systems\t2020 - 2022", "Software Engineer"])
        self.assertJob(["Software Engineer | Acme Systems | Jan 2020 to Till Date"])

    def test_spaced_heading(self):
        self.assertEqual(parse_lines("S K I L L S", "Python, Go")["skills"], ["Python", "Go"])

    def test_undated_experience_is_kept(self):
        jobs = parse_lines("EXPERIENCE", "Helped a local shop with its website")["experience"]
        self.assertEqual(jobs[0]["description"], ["Helped a local shop with its website"])

    def test_dotted_skill_names_survive(self):
        self.assertEqual(parse_lines("SKILLS", ".NET, Node.js, C++")["skills"], [".NET", "Node.js", "C++"])

    def test_empty_input(self):
        self.assertEqual(parse_lines()["skills"], [])
