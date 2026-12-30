"""Fictional resumes built in memory for tests."""

import io

import docx
import pymupdf

LEFT, RIGHT = 50, 430


def make_pdf(rows, **save_options):
    """rows: list of [(x, text), ...]; each row is one baseline."""
    document = pymupdf.open()
    page = document.new_page()
    y = 50
    for row in rows:
        for x, text in row:
            page.insert_text((x, y), text, fontsize=10)
        y += 14
    return document.tobytes(**save_options)


def single_column_pdf():
    return make_pdf(
        [
            [(LEFT, "Asha Example")],
            [(LEFT, "Pune, India | +91 98765 43210 | asha@example.com | github.com/asha-example")],
            [(LEFT, "SUMMARY")],
            [(LEFT, "Backend developer with three years of")],
            [(LEFT, "experience in Python services.")],
            [(LEFT, "TECHNICAL SKILLS")],
            [(LEFT, "Languages: Python, JavaScript")],
            [(LEFT, "Cloud: AWS (EC2, S3), Docker")],
            [(LEFT, "WORK EXPERIENCE")],
            [(LEFT, "Acme Systems"), (RIGHT, "Pune")],
            [(LEFT, "Software Engineer"), (RIGHT, "Jan 2022 - Present")],
            [(LEFT, "-  Built REST APIs in Django that serve")],
            [(LEFT + 12, "internal teams")],
            [(LEFT, "-  Reduced report time by 40%")],
            [(LEFT, "Beta Labs"), (RIGHT, "Mumbai")],
            [(LEFT, "Developer Intern"), (RIGHT, "Jun 2021 - Dec 2021")],
            [(LEFT, "-  Wrote unit tests")],
            [(LEFT, "PROJECTS")],
            [(LEFT, "Expense Tracker | React, Django")],
            [(LEFT, "-  Tracks monthly spending")],
            [(LEFT, "EDUCATION")],
            [(LEFT, "B.Tech in Computer Science"), (RIGHT, "2017 - 2021")],
            [(LEFT, "Example University")],
            [(LEFT, "CERTIFICATIONS")],
            [(LEFT, "-  AWS Cloud Practitioner")],
        ]
    )


def two_column_pdf():
    left = ["SKILLS", "Python programming", "Django framework", "PostgreSQL database", "Docker containers",
            "EDUCATION", "B.Sc Physics degree", "Example College", "CERTIFICATIONS", "Scrum Master course"]
    right = ["EXPERIENCE", "Software Engineer | Acme Systems", "Jan 2020 - Mar 2023", "- Built payment services",
             "- Maintained data pipelines", "PROJECTS", "Weather Station", "- Reads sensors every minute",
             "- Shows charts of readings", "- Sends alerts"]
    return make_pdf([[(LEFT, "Ravi Example")], *[[(LEFT, a), (260, b)] for a, b in zip(left, right)]])


def make_docx():
    document = docx.Document()
    for text in ["Asha Example", "asha@example.com", "Professional Summary", "Python developer.", "Skills"]:
        document.add_paragraph(text)
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Python", "Django"
    document.add_paragraph("Experience")
    document.add_paragraph("Software Engineer, Acme Systems\tJan 2022 – Present")
    document.add_paragraph("Built APIs", style="List Bullet")
    document.add_paragraph("Languages")
    document.add_paragraph("English, Hindi")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
