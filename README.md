# JobHunt AI

A personal job-search platform: collect jobs, match them to your resumes, tailor a resume, contact people, and track applications.

**Current state:** all eight planned phases are built. See [implementation status](docs/IMPLEMENTATION_STATUS.md) for what has been tested and the known limitations.

## Requirements

- Python 3.11 or later
- Node.js 20.19+ or 22.13+
- Docker Desktop, or your own PostgreSQL server

## Setup (Windows PowerShell)

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace both placeholders. Generate a value for each with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Then, from the project root:

```powershell
docker compose up -d --wait

cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate

cd ..\frontend
npm.cmd install
```

To use your own PostgreSQL server, skip `docker compose` and set the `POSTGRES_*` values in `.env`. The database user needs permission to create databases for the tests to run.

## Run

Start Docker Desktop, then use two terminals from the project root:

```powershell
docker compose up -d --wait
cd backend
.venv\Scripts\python manage.py runserver
```

```powershell
cd frontend
npm.cmd run dev
```

Open http://127.0.0.1:5173.

## Collect jobs

Add the starter sources once, then collect whenever you like:

```powershell
cd backend
.venv\Scripts\python manage.py add_starter_sources
.venv\Scripts\python manage.py collect_jobs
```

The starter list has over 110 companies, from startups to Amazon, Microsoft and JPMorgan Chase. Collecting all of them takes a few minutes. The button reads four at a time, so it is faster than the command.

You can also use **Collect jobs** on the All Jobs page, and add or edit sources in Settings. `collect_jobs --source lever-zeta` collects one source. The command exits with an error if any source fails, so it can be scheduled later with Windows Task Scheduler.

### Jobs from LinkedIn, Naukri and other sites

Use **Save a job** on the All Jobs page. That page also has a bookmark that fills in the form from the job you are viewing. See [job sources](docs/JOB_SOURCES.md).

## Match scores

Scores update automatically after you save a resume or your settings, and after jobs are collected. Only resumes saved as reviewed are used. After changing the matching code, run `python manage.py match_jobs`. See [matching](docs/MATCHING.md) for how scores work.

## Tailor a resume

Open a job, choose the resume to start from, and create a tailored version. Review it, then finish it to get the DOCX and PDF. All versions are listed under My Resumes.

This works without AI: skills and projects are reordered for the job, and you edit the wording yourself. For AI wording suggestions:

1. Create a key at https://console.groq.com/keys. In the Groq console's Data Controls, turn on Zero Data Retention if you do not want your resume text kept.
2. Set `GROQ_API_KEY` in `.env`.
3. Restart the backend. It does not notice changes to `.env` by itself.

See [tailoring](docs/TAILORING.md) for what is sent and how suggestions are checked.

## Find contacts

Open a job and choose **Find contacts**. Confirm the company's website, then use **Find HR contacts** or **Find employees**. Searching needs a key from at least one of Hunter, Apollo or Skrapp. With several, the next is tried when one has no credits left or finds nobody. Set the keys in `.env` and restart the backend. You can add contacts manually without one. See [contacts](docs/CONTACTS.md) for credits and what each status means.

Everyone you save is listed under **Contacts**, by company, so you can write to them again without another search.

## Send emails

Choose **Write email** beside a contact, edit the draft, and approve it. Drafts work straight away; sending needs a one-time Google setup described in [outreach](docs/OUTREACH.md).

## Track applications

Save a job or set its status on the job page, and it appears under **Applications**. Open it there to record the application date, resume used, contact and notes, and to see its history.

The app never applies for you. After applying on the employer's site, set the status to **Applied**. The only automatic changes come from emails you send: a saved or untracked job moves to HR Contacted or Referral Requested, and the contact is filled in. Later statuses are never moved back.

## Check

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

Runs Django checks, the migration check, backend tests, frontend lint and the frontend build.

## Your data

- Data is stored in the Docker volume `jobhunt-ai_db-data`. `docker compose down` keeps it; `docker compose down -v` **deletes it**.
- Uploaded and tailored resumes are stored in `media/`, which is git-ignored and has no public URL. Back it up together with the database.
- PostgreSQL sets its password when the volume is first created, so changing `POSTGRES_PASSWORD` later does not change the database's password.
- There is no login. Keep the app on localhost.

## Documentation

- [Project plan](docs/PROJECT_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API](docs/API.md)
- [Job sources](docs/JOB_SOURCES.md)
- [Matching](docs/MATCHING.md)
- [Tailoring](docs/TAILORING.md)
- [Contacts](docs/CONTACTS.md)
- [Outreach and Gmail](docs/OUTREACH.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)
