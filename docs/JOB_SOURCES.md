# Job Sources

Checked on 2026-12-30. Re-check a provider's terms before raising how often it is used.

| Source | Type | Access | Minimum interval |
|---|---|---|---|
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | One company's board | Public API; reading needs no key | 2 minutes |
| [Lever](https://github.com/lever/postings-api) | One company's board | Public API; published postings are publicly viewable | 2 minutes |
| [Himalayas](https://himalayas.app/api) | Remote-job search | Free public API; no key needed | 1 hour |

## Himalayas terms and how they are met

| Term | In the app |
|---|---|
| Use the application link unchanged | The original link is stored and used for Apply |
| Show Himalayas as the source | "Source: Himalayas" on every listing, linking to the job there |
| Show jobs only on sites you operate; do not pass them on | The app is local and has no feed or export |
| Remove expired jobs | Hidden once their expiry date passes |

## Considered but not used

| Source | Reason |
|---|---|
| Remotive | Its free API returned only 10 jobs in total |
| Jobicy, We Work Remotely, Arbeitnow | Usable feeds, but Himalayas already covers remote jobs and can filter by country |
| Ashby | Public company boards; a good next collector |
| LinkedIn, Naukri | No unrestricted job API assumed; scraping is excluded |

## How collection works

1. Fetch from the source, with timeouts and a response size limit.
2. Convert each posting to a common format. HTML becomes plain text.
3. Apply the source's title and location filters.
4. Store new jobs, update known ones and skip duplicates. One bad posting does not stop the rest.
5. For company boards, close jobs that are gone. This is skipped if anything failed, so an outage never hides jobs.

## Adding a source type

Write a `Collector` in `backend/integrations/job_sources/`, add it to `COLLECTORS`, add its settings serializer in `apps/jobs/serializers.py`, and add its type to `JobSources.jsx`.
