# Implementation Status

Last updated: 2026-12-31

| Phase | Status |
|---|---|
| 1. Foundation | Complete |
| 2. Resume management | Complete |
| 3. Job collection | Complete |
| 4. Matching and dashboard | Complete |
| 5. Resume tailoring | Complete |
| 6. Contact discovery | Built. Contact search not yet tried with the real service |
| 7. Gmail and outreach | Complete |
| 8. Tracker and final testing | Complete, awaiting review |

## Phase 1: completed

- Django, DRF and PostgreSQL 16 in Docker, configured from `.env`
- Models and migrations for all planned tables, with ownership and database constraints
- Default local user; writes from untrusted origins rejected
- Health, dashboard summary and profile APIs
- React app with navigation, dashboard and a working Settings page (Module A)
- Loading, empty and error states

## Phase 1: verified

- 18 backend tests pass against PostgreSQL
- Django system check, migration check, frontend lint and production build pass
- Browser test through the running app: navigation, invalid and valid profile save, reload, unknown page, mobile width, backend failure and retry

The browser test was a one-off and is not in the repository.

## Phase 2: completed

- Upload, list, rename, categorize, replace, download and delete PDF and DOCX resumes
- File checks: extension, signature, size (5 MB by default), readability, PDF password, page count, duplicates
- Rule-based extraction of contact, summary, skills, experience, projects, education, certifications and achievements; unrecognized sections are kept as "other"
- Editor shown next to the extracted text; saving marks the resume as reviewed

## Phase 2: verified

- 40 backend tests pass (22 new), covering parsing, file validation, storage cleanup and ownership
- Browser test of the full resume workflow, desktop and mobile width, using a temporary database

## Phase 3: completed

- Collectors for Greenhouse, Lever and Himalayas; see [job sources](JOB_SOURCES.md)
- Title and location filters per source; sources can be added, edited and paused in Settings
- Duplicate detection by source ID, normalized URL, and employer board versus aggregator
- Closed and expired jobs are hidden; errors, counts and times are recorded per source
- `add_starter_sources` and `collect_jobs` commands, plus a Collect jobs button
- All Jobs page with search, source filter and paging; job detail page with Apply link

## Phase 3: verified

- 66 backend tests pass (26 new), using canned API responses
- Live collection from all ten starter sources
- Browser test of browsing, searching, collecting and managing sources, using a temporary database

## Phase 4: completed

- Matching engine without AI, scoring every open job against every reviewed resume; see [matching](MATCHING.md)
- Recommended resume, matching skills, missing skills, and a reason for each part of the score
- Automatic recalculation after resume, profile, preference and collection changes
- Adjustable weights in Settings
- Dashboard with the best unreviewed matches
- Filters: role, company, location, experience, score, work mode, status and source. Sorting: match, date, company
- Save a job or set its application status (brought forward because the status filter needs it)

## Phase 4: verified

- 88 backend tests pass (22 new)
- Scores reviewed by hand on the 165 collected jobs with real resumes
- Browser test of the dashboard, filters, sorting, saving, status and weights, on a temporary copy of the database

## Phase 5: completed

- Tailored versions from a reviewed resume, with or without AI; see [tailoring](TAILORING.md)
- Groq integration behind a replaceable provider interface
- Fact check on AI suggestions, locked employment and education facts, warnings for unsupported edits
- Match score for each version, compared with the original resume
- Review and edit page, version history, DOCX and PDF export
- Resume versions section under My Resumes; the latest finished version is linked to the job's application

## Phase 5: verified

- 109 backend tests pass (21 new)
- Browser test of the whole workflow, on a temporary copy of the database, with **simulated** AI replies
- Exported DOCX and PDF checked by eye and by reading their text back

One real Groq request has succeeded: 16 suggestions, all passing the fact check. One request is too few to judge how reliable the suggestions are.

## Phase 6: completed

- Hunter.io integration behind a replaceable provider interface; see [contacts](CONTACTS.md)
- HR and employee contacts kept separately, ranked by email status and relevance to the job
- Website confirmation before any search, with suggestions
- Verification statuses with reasons, source and profile links, email check, and email lookup by name
- Manual contacts, and clear results when nobody is found

## Phase 6: verified

- 124 backend tests pass (15 new), using canned Hunter replies
- Browser test of the whole workflow on a temporary copy of the database, with **simulated** Hunter replies
- Reply format checked against Hunter's live API using its public test key, which returns fixed sample data

Real website suggestions work with the configured key.

**Not verified:** a real contact search, because it uses paid credits. How many contacts it finds for these companies is unknown.

## Added after phase 8: more contact providers

- Apollo and Skrapp beside Hunter, tried in order when one fails, has no credits left or finds nobody
- Tested only with **simulated** replies built from each provider's documentation. No real request has been made to the two new providers

## Added after phase 8: contact directory

- Contacts page grouped by company, with search, adding by company name, last emailed date and writing emails
- Saved contact counts in the job list, and a warning before searching a company again

## Phase 7: completed

- HR emails and referral requests from a template or AI, checked against the attached resume; see [outreach](OUTREACH.md)
- Editing, attachment choice, final review and explicit approval
- Gmail sign-in with send-only access, encrypted token storage, expiry handling and disconnect
- Protection against double sending, unclear results, unverified recipients and bulk use
- Outreach History page, and job status updates after sending

## Phase 7: verified

- 139 backend tests pass (15 new)
- Browser test of connecting, writing, approving and sending on a temporary copy of the database, with a **simulated** Google
- Real Groq emails written from a fictional resume pass the fact check
- Real Google sign-in, and a real test email accepted by Gmail (2026-12-31)

**Not verified:** a real outreach email with a resume attached.

## Phase 8: completed

- Applications page with status filters, and a page per application: status, date, resume used, contact, notes and history
- Status history, combined with sent emails
- Automatic status after an outreach email; every other change is manual
- Dashboard numbers link to the matching pages

## Phase 8: verified

- 145 backend tests pass (6 new)
- Browser test of the main workflow from an empty database, using a fictional resume: upload and review, collect, match, tailor, download DOCX and PDF, add a contact, write an email, approve and send, track
- In that test, job collection (one Lever board) and Groq were real. Google was **simulated**, and the contact was added **manually** instead of through Hunter
- All main pages checked at mobile width
- No known vulnerabilities in the frontend's production packages (`npm audit`, 2026-12-31)

## More job sources: completed (2026-12-31)

- Collectors for Ashby, SmartRecruiters, Workday, Oracle Recruiting, Eightfold, Rippling and Amazon
- Starter list of 112 companies and Amazon; see [job sources](JOB_SOURCES.md)
- Save a job from LinkedIn, Naukri or any other site, by form or bookmark
- Import of jobs from LinkedIn alert emails, with optional permission to read Gmail
- The Collect jobs button reads four sources at a time

## More job sources: verified

- 196 backend tests pass, including follow-up emails
- The alert reader found all six jobs in one real LinkedIn email
- All boards read live. Collecting from the first 93 and Himalayas in the browser took 62 seconds and stored 735 jobs, using a temporary database
- Browser test of the save form and the bookmark's code, against a stand-in LinkedIn page

## Not verified with the real service

- Collecting from Microsoft: its site was still refusing requests after testing
- Importing alerts from the real Gmail
- A follow-up email sent through the real Gmail, and how it is grouped for the recipient
- The bookmark on the real LinkedIn and Naukri sites

- A contact search with any provider
- An outreach email with a resume attached, sent through the real Gmail

## Known limitations

- The app does not look for replies. With job alerts allowed, it opens only LinkedIn's alert emails.
- Hunter files software engineers under its broader IT department, so employee results can include IT support.
- Contacts are not filtered by country.

- The fact check compares words and numbers, not meaning. Review each AI suggestion.

- Only skills in the program's list, plus distinctive terms from the resume, are recognized in job text.
- Preferred salary is not part of the score, since the agreed weights do not include it and few jobs state one.
- The first recalculation after a server start takes about 14 seconds for 780 jobs (estimated from 168); later ones are much faster.

- Required experience is read from the description by rules, and is left empty when unclear.
- Most employers do not publish salaries. Work mode is empty when the source does not state it.
- The same role posted separately for two cities appears twice.
- Job sources and jobs are shared, not per user; revisit when login is added.
- Scheduled collection is not set up.

- Extraction is heuristic. Unusual layouts, undated jobs and headings outside the known list may need correction.
- Scanned PDFs are stored but not read (no OCR); details can be typed in.
- Replacing a file discards earlier corrections, after a confirmation.
- Leaving the editor through an in-app link does not warn about unsaved changes; closing or reloading the tab does.
- No login. Local use only.

## Credentials

Everything else works without keys. AI wording needs `GROQ_API_KEY`. Contact search needs a key from at least one provider; see [contacts](CONTACTS.md). Sending needs a Google OAuth client; see [outreach](OUTREACH.md).
