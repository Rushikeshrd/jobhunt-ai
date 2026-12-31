# JobHunt AI: Architecture

A modular monolith: one Django API, one React app, one PostgreSQL database.

```text
Browser → Vite dev server :5173 → /api proxy → Django :8000 → PostgreSQL :5433
                                                  ├→ media/ (private files)
                                                  └→ integrations/ (external APIs)
```

## Folder structure

```text
backend/
  config/            settings, root URLs
  apps/
    common/          base model, health, dashboard summary, error format
    profiles/        user, profile, preferences, local-user authentication
    resumes/         original resumes, tailored versions
    jobs/            companies, sources, jobs
    matching/        match results
    contacts/        HR and referral contacts
    applications/    tracker
    outreach/        email drafts and history
  integrations/      job_sources, contact_discovery, gmail, ai
frontend/src/        components, layouts, pages, services, hooks
media/               uploaded and generated files (git-ignored)
docs/  scripts/
```

Views handle HTTP, services hold business rules, and `integrations/` holds all external calls. Business code never calls an external API directly.

## Data model

| Table | Owner | Key rules |
|---|---|---|
| User | n/a | UUID key; custom model from the start, since swapping later is painful |
| UserProfile, UserPreferences | 1:1 user | Minimum salary cannot exceed maximum |
| Resume | user | Same file cannot be uploaded twice; parsed data is JSON |
| TailoredResumeVersion | user | Version number unique per user and job; keeps a snapshot of its source |
| Company, JobSource, Job | shared | Public data; jobs unique by normalized URL hash and by source + external ID |
| JobMatch | user | One per job and resume; at most one recommended resume per job |
| Contact | user | Verified or Public status requires an email; one record per company and email |
| ContactSearch | user | Last lookup per company and contact type |
| Application | user | One per user and job |
| StatusChange | via application | One row per status change; deleted with the application |
| OutreachEmail | user | Cannot be `sending` or `sent` without an approval timestamp |
| GmailAccount | user | One per user; the token is stored encrypted |

The rules above are database constraints, not just application checks. Deleting an original resume keeps its tailored versions and history.

## Key decisions

- **PostgreSQL in Docker on port 5433.** Not installed natively, and 5432 is used by other local projects. Any PostgreSQL works by changing `.env`.
- **Local user instead of login.** `LocalUserAuthentication` supplies one default user when `LOCAL_SINGLE_USER_MODE=True`. Views use `request.user`, so real authentication replaces one class.
- **Vite proxy instead of CORS.** The browser sees one origin, so no CORS package is needed.
- **No Django admin or browsable API.** Fewer exposed pages in an app without login.
- **Resume parsing without AI.** `resumes/parsing/extract.py` turns a file into text lines and `parser.py` sorts them into sections using rules. It only copies text from the file. `ParsedResumeSerializer` defines the JSON structure that matching and tailoring will use.
- **Tailoring limits the AI to wording.** `resumes/tailoring/builder.py` reorders content and asks for rewrites of existing text only; `facts.py` rejects unsupported ones; `documents.py` renders both files. The AI never produces the document or its facts. See [tailoring](TAILORING.md).
- **Contact status is decided by rules.** Providers report facts, and `judge` in `contact_discovery/base.py` maps them to a status, so all providers follow the same rules. A pattern-based guess is never treated as verified. The user confirms each company website before a search. See [contacts](CONTACTS.md).
- **Contact providers are tried in order.** `_first_answer` in `contacts/services.py` moves on after a failure or an empty result, but stops when a person has opted out.
- **Sending happens at most once per approval.** The email is marked `sending` in the database before Gmail is contacted, so a second click is refused. An unclear result is reported, never retried. See [outreach](OUTREACH.md).
- **Google over plain HTTPS.** Sign-in and sending are three calls, so Google's client libraries are not needed. `cryptography` encrypts the token.
- **One function changes application status.** `set_status` in `applications/services.py` is used by the job page, the tracker and outreach, so every change is recorded once. History is built from status changes and sent emails, not stored twice.
- **The applied resume stays fixed.** Finishing a new tailored version updates the application's resume only until an application date is set.
- **PyMuPDF for PDF export.** It is already used for reading PDFs and needs neither LibreOffice nor Word.
- **Matching without AI.** `matching/engine.py` is pure Python with no database access; `matching/services.py` loads and stores. AI is only for wording. Scores are stored and rebuilt when their inputs change.

## Security

- Servers and database listen on localhost only.
- With no login, another website open in the browser could try to post to the API. State-changing requests from an untrusted `Origin` are rejected, and only JSON bodies are accepted, except multipart on the resume upload endpoints.
- `media/` has no public URL. Downloads go through owner-checked views, and stored names are random.
- Contact details are not included in AI requests. Resume text is sent only when AI wording is chosen for a version.
- Links from outside services are stored only if they are ordinary web addresses, and lookups are logged without names or emails.
- Gmail access is limited to sending. Sign-in uses PKCE and a one-time state that expires after 10 minutes.
- API keys and client secrets live only in `.env`. Startup fails if required ones are missing.
- **Do not expose this app to a network while single-user mode is on.**
