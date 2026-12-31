# API

Base URL: `http://127.0.0.1:8000/api`. Requests and responses are JSON. There is no login in local mode.

## Errors

```json
{"error": {"message": "Please correct the highlighted fields.", "details": {"preferences": {"max_salary": ["..."]}}}}
```

`details` is `null` unless specific fields failed. Common codes: 400 invalid input, 403 untrusted origin or single-user mode off, 404 not found, 409 not allowed in the current state, 415 wrong body type, 502 AI, contact provider or Google sign-in failed, 503 database unavailable. The health endpoint uses its own format, shown below. Unexpected 500 errors use Django's default HTML page.

## GET /health/

200 `{"status": "ok", "database": "connected"}`, or 503 `{"status": "error", "database": "unavailable"}`.

## GET /dashboard/summary/

| Field | Meaning |
|---|---|
| `total_jobs` | Active jobs collected |
| `relevant_jobs` | Active jobs whose recommended resume scores at or above the threshold, posted in the last 30 days |
| `saved_jobs` | Applications currently in Saved status |
| `applications_submitted` | Applications with an applied date, whatever their current status |
| `emails_sent` | Outreach emails sent |
| `relevant_threshold` | `RELEVANT_MATCH_THRESHOLD` from `.env` |

## GET /profile/

```json
{
  "profile": {
    "full_name": "", "email": "", "total_experience_years": null,
    "current_designation": "", "skills": [], "notice_period_days": null,
    "updated_at": "2026-01-01T00:00:00Z"
  },
  "preferences": {
    "preferred_roles": [], "preferred_locations": [], "work_modes": [],
    "min_salary": null, "max_salary": null, "salary_currency": "INR",
    "matching_weights": {"skills": 40, "role": 20, "experience": 15, "projects": 10, "location": 10, "education": 5}
  }
}
```

## PATCH /profile/

Send any subset of the fields above; the response is the full updated object. If any field is invalid, nothing is saved.

- `work_modes`: any of `remote`, `hybrid`, `onsite`
- `total_experience_years`: 0 to 60, one decimal place, returned as a string
- `notice_period_days`: 0 to 365
- Salaries are yearly, and the minimum cannot exceed the maximum
- `salary_currency`: three capital letters
- `matching_weights`: all six whole numbers, adding up to 100
- Lists are trimmed and duplicates removed, ignoring case

## Resumes

| Method and path | Purpose |
|---|---|
| `GET /resumes/` | List resumes, without extracted details |
| `POST /resumes/` | Upload. Multipart: `file` (required), `title`, `category`. Returns 201 with the full resume |
| `GET /resumes/{id}/` | Full resume with `parsed_data` and `raw_text` |
| `PATCH /resumes/{id}/` | JSON: any of `title`, `category`, `parsed_data`. Sending `parsed_data` sets `reviewed_at` |
| `DELETE /resumes/{id}/` | Delete the resume and its file. Returns 204 |
| `GET /resumes/{id}/file/` | Download the original file |
| `PUT /resumes/{id}/file/` | Multipart `file`: replace the file, extract again and clear `reviewed_at` |

- `category`: `backend`, `full_stack`, `ai_ml` or `other`
- `parse_status`: `parsed` or `failed`; `parse_error` explains a failure. The file is kept either way.
- Rejected files return 400 with the reason in `details.file`.

`parsed_data` is always replaced as a whole:

```json
{
  "contact": {"name": "", "email": "", "phone": "", "location": "", "links": []},
  "summary": "",
  "skills": [],
  "experience": [{"title": "", "company": "", "location": "", "start_date": "", "end_date": "", "description": []}],
  "education": [{"degree": "", "institution": "", "start_date": "", "end_date": "", "details": []}],
  "projects": [{"name": "", "link": "", "technologies": [], "description": []}],
  "certifications": [],
  "achievements": [],
  "other": ""
}
```

## Tailored resumes

| Method and path | Purpose |
|---|---|
| `GET /ai/status/` | `{"available": true, "name": "Groq openai/gpt-oss-120b"}` |
| `GET /tailored-resumes/` | List versions. `?job={id}` limits it to one job. Each has `match`: `score`, `original_score`, breakdown and skills |
| `POST /tailored-resumes/` | Create a draft: `job`, `resume` and `use_ai`. If the AI fails, nothing is saved |
| `GET /tailored-resumes/{id}/` | Full version with content, suggested changes, warnings and match |
| `PATCH /tailored-resumes/{id}/` | Replace a draft's `content`, in the same format as `parsed_data`. Changed locked facts are rejected |
| `DELETE /tailored-resumes/{id}/` | Delete the version and its files |
| `POST /tailored-resumes/{id}/finalize/` | `{"confirmed": true}`: create the files and lock the version |
| `POST /tailored-resumes/{id}/copy/` | Start a new draft from this version |
| `GET /tailored-resumes/{id}/file/docx/` or `/pdf/` | Download a finished file |

## Jobs

| Method and path | Purpose |
|---|---|
| `GET /jobs/` | Open jobs, best match first, 25 per page. See the filters below |
| `POST /jobs/` | Save a job found elsewhere: `url`, `title`, `company`, and optional `location`, `work_mode`, `description`. Returns `id` and `created`; an existing link gives 200 |
| `POST /jobs/import-alerts/` | Add jobs from LinkedIn's alert emails. Returns `emails`, `found`, `created` and `unreadable`. 502 if Gmail cannot be read |
| `GET /jobs/{id}/` | One job with its plain-text `description` and `matches` for every reviewed resume, including `score_breakdown`. Closed jobs stay available with `is_active: false` |
| `PUT /jobs/{id}/application/` | Set the application status: `{"status": "saved"}` |
| `DELETE /jobs/{id}/application/` | Stop tracking a saved job. 409 once it has further history; use the endpoint below instead |

The list returns `count`, `next`, `previous` and `results`. Unknown experience, salary and dates are `null`; other unknown values are empty strings. Each job has `match` (the recommended resume's result, or `null`) plus `application_status` and `application_id` (both `null` if the job is not tracked).

| Filter | Meaning |
|---|---|
| `role` | Words in the title |
| `company`, `location` | Text contained in the field. Bangalore also finds Bengaluru |
| `search` | Words in the title, company or location |
| `max_experience` | Jobs needing at most this many years. Jobs that do not say are included |
| `min_score` | 0 to 100 |
| `posted_within` | Posted in the last this many days. Without a posting date, the day it was added counts. The app asks for 30 unless the user chooses otherwise |
| `work_mode` | `remote`, `hybrid` or `onsite` |
| `status` | `none`, `saved`, `applied`, `hr_contacted`, `referral_requested`, `interview`, `rejected` or `offered` |
| `source` | Source id |
| `sort` | `match` (default), `latest` or `company` |
| `page` | Page number |

## Applications

An application is created by setting a job's status, so there is at most one per job.

| Method and path | Purpose |
|---|---|
| `GET /applications/` | Every tracked job, most recently updated first |
| `GET /applications/{id}/` | One application, with `resume_options`, `contact_options` and `history` |
| `PATCH /applications/{id}/` | Any of `status`, `notes`, `applied_on` (date or `null`), `resume` (`{"type": "tailored" or "original", "id"}` or `null`) and `contact` (id or `null`) |
| `DELETE /applications/{id}/` | Stop tracking, whatever the status. Deletes the notes and status history; sent emails are kept |

`history` lists status changes and sent emails, newest first. Changing the status to `applied`, `interview` or `offered` fills in an empty application date with the current time; `saved` clears it.

## Contacts

| Method and path | Purpose |
|---|---|
| `GET /jobs/{id}/contacts/` | Contacts at the job's company, best first, with `providers` (`key` and `label`, in the order tried; empty without a key), `domain`, `likely_domain` and past `searches` |
| `POST /jobs/{id}/contacts/` | Add one: `contact_type`, `name`, `designation`, `email`, `profile_url`, `source_url`. The status is set by the server |
| `GET /jobs/{id}/contacts/domain/` | Suggested websites for the company |
| `PUT /jobs/{id}/contacts/domain/` | Confirm the company's website: `domain` |
| `POST /jobs/{id}/contacts/search/` | Search and save: `contact_type` is `hr` or `employee`. Optional `provider` asks only that one. Returns `providers` that answered and `problems` with those that did not |
| `GET /contacts/` | Every saved contact grouped into `companies`, each with `contacts` and the `jobs` an email could be about; also `providers` and `company_names` |
| `POST /contacts/` | Add one by company name: `company` and the same fields as above. Creates the company if it is new |
| `POST /contacts/{id}/verify/` | Check the email again |
| `POST /contacts/{id}/bounced/` | Report that an email bounced, which blocks the address. `DELETE` undoes it |
| `POST /contacts/{id}/find-email/` | Look up the email of a named person |
| `DELETE /contacts/{id}/` | Delete a contact |

`verification_status` is `verified`, `public`, `unverified`, `invalid` or `not_found`; `status_note` gives the reason. `can_email` is true for the first three.

## Outreach

| Method and path | Purpose |
|---|---|
| `GET /outreach/` | Drafts and sent emails. `?job={id}` limits it to one job |
| `POST /outreach/` | Create a draft: `job`, `contact`. Returns 200 with the existing draft if there is one |
| `GET /outreach/{id}/` | Full email with `attachment_options`, `warnings` and `previous_emails` |
| `PATCH /outreach/{id}/` | Change `subject`, `body` or `attachment` (`{"type": "tailored" or "original", "id"}` or `null`) |
| `DELETE /outreach/{id}/` | Delete an unsent email |
| `POST /outreach/{id}/follow-up/` | Create a draft that follows up a sent email. Returns 200 with the existing draft if there is one, and 409 if the email was not sent |
| `POST /outreach/{id}/suggest/` | AI text as `body`. It is not saved |
| `POST /outreach/{id}/send/` | `{"confirmed": true, "updated_at": "..."}`, with the `updated_at` that was shown. 409 if the email has changed, was sent or is being sent |

`is_follow_up`, `can_follow_up` and `followed_up_at` describe follow-ups. Contacts have `last_email_id`, the email to follow up.

A failed send returns 200 with `status: "failed"` and `error_message`.

## Gmail

| Method and path | Purpose |
|---|---|
| `GET /gmail/` | `configured`, `connected`, `needs_reconnect`, `email` and `can_read` |
| `POST /gmail/` | Start connecting. Returns Google's sign-in `url`. `{"read": true}` also asks to read mail, for job alerts |
| `DELETE /gmail/` | Disconnect. `revoked` tells whether Google confirmed it |
| `POST /gmail/test/` | Send a fixed test message to the connected address only |
| `GET /gmail/callback/` | Google returns here; redirects to Settings |

## Job sources

| Method and path | Purpose |
|---|---|
| `GET /job-sources/` | List sources with their last result and error. Saved and imported jobs have sources with `collector: "manual"`, which cannot be changed or collected |
| `POST /job-sources/` | Add a source: `collector` and `config`. Company boards are checked before saving |
| `PATCH /job-sources/{id}/` | Change `is_active` or `config` |
| `DELETE /job-sources/{id}/` | Delete a source and its jobs. Jobs with an application, email or tailored resume are kept as jobs added by hand |
| `POST /job-sources/{id}/collect/` | Collect now. Returns the source; a failure at the source appears in `last_error` with status 200 |

`config` always accepts `title_keywords` and `locations`; an empty list keeps everything.

- `greenhouse`, `lever`, `ashby` and `rippling`: also `company` and `board`
- `smartrecruiters`: also `company`, `board` and `country`
- `workday`: also `company`, `board` (such as `visa.wd5/Visa`) and `search`
- `oracle`: also `company`, `board` (such as `jpmc.fa/CX_1001`) and `country`
- `eightfold`: also `company`, `board`, `country` and `search`
- `himalayas` and `amazon`: also `queries` (1 to 5) and `country` (two capital letters, or empty)
