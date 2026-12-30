# JobHunt AI: Project Plan

Personal job-search platform. Single local user now; every private record has an owner so login can be added later.

## Target workflow

Upload resumes → collect jobs → match → recommend resume → tailor → review and export → find contact → draft email → approve and send → track.

## Phases

| # | Phase | Done when |
|---|---|---|
| 1 | Foundation | PostgreSQL, Django and React run together; all core tables migrated; profile saves through the UI; dashboard shows real counts |
| 2 | Resume management | PDF/DOCX upload is validated and parsed; parsed data can be corrected; several originals supported |
| 3 | Job collection | `manage.py collect_jobs` stores deduplicated jobs from 2–3 permitted sources and records errors |
| 4 | Matching and dashboard | Every job is scored against every resume without AI; filters and sorting work |
| 5 | Resume tailoring | Reviewed, fact-checked tailored version exports to DOCX and PDF with history |
| 6 | Contact discovery | HR and referral contacts stored with source and verification status |
| 7 | Gmail and outreach | Draft → edit → explicit approval → send, with stored history |
| 8 | Tracker and final testing | Status tracking complete; main workflow tested end to end |

Each phase ends with passing backend tests, frontend lint and build, and updated docs. Work stops for review between phases.

Module A (profile and preferences) was not assigned to a phase in the brief. It is in Phase 1 because matching depends on it and it exercises API reads and writes.

## Dependencies by phase

| Phase | Backend | Frontend |
|---|---|---|
| 1 | Django 5.2 LTS, DRF, psycopg 3, python-dotenv | React 19, Vite, Tailwind 4, React Router, Axios, Lucide |
| 2 | PyMuPDF, python-docx | none |
| 3 | requests | none |
| 5 | none (AI providers called over HTTP) | none |
| 7 | cryptography (Google called over HTTP) | none |

## Job sources

Greenhouse, Lever and Himalayas. See [job sources](JOB_SOURCES.md) for terms and the sources considered.

## Credentials needed

| Credential | Phase | Without it |
|---|---|---|
| Groq API key | 5, 7 | Matching still works; AI wording suggestions are unavailable |
| Hunter.io API key | 6 | Contacts can only be added manually |
| Google OAuth client (Gmail API enabled) | 7 | Drafting works; sending does not |

## Risks

| Risk | Response |
|---|---|
| Resume layouts parse badly | User reviews and corrects parsed data before it is used |
| AI invents facts | Structured output validated against the source resume; user review required |
| PDF export on Windows (LibreOffice not installed) | Resolved: PyMuPDF renders the PDF |
| Contact email unavailable | Show profile or source URL; never guess |
| No login in local mode | Bind to localhost only; reject untrusted origins |
