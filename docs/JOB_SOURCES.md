# Job Sources

Checked on 2027-01-01. Re-check a provider's terms before raising how often it is used.

| Source | Type | Access | Minimum interval |
|---|---|---|---|
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | One company's board | Public API; reading needs no key | 2 minutes |
| [Lever](https://github.com/lever/postings-api) | One company's board | Public API; published postings are publicly viewable | 2 minutes |
| [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | One company's board | Public API; no key needed | 2 minutes |
| [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) | One company's board | Published postings can be read without a key, though its documentation also describes keys | 30 minutes |
| Workday | One company's career site | The requests its public career page makes; undocumented, no key. Each site's robots.txt was checked | 30 minutes |
| Oracle Recruiting | One company's career site | Same as Workday. These hosts publish no robots.txt | 30 minutes |
| Eightfold | One company's career site | Same as Workday; robots.txt allows this address. Refuses fast reading | 1 hour |
| Rippling | One company's board | Public address behind ats.rippling.com; no key | 30 minutes |
| Amazon | Search on amazon.jobs | Public search; robots.txt allows it | 30 minutes |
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
| Workable, Recruitee | Public boards, but none of the companies tried had software jobs in India |
| LinkedIn, Naukri | No open job API, and scraping is excluded. LinkedIn alert emails are imported, and other jobs are saved by hand; see below |
| Nike, Flipkart, Uber | Their robots.txt does not allow automated reading of the job list |
| Google, Apple, Deloitte, Cognizant, Capgemini, TCS, Infosys, LTIMindtree, GlobalLogic, Intuit, EA, Teradata, ServiceNow | No usable public feed found. Save their jobs by hand, or use LinkedIn alerts |
| Autodesk | Its Workday site has only three old jobs |
| PhonePe, Zomato and others with their own career sites | No public board found. Save their jobs by hand |

## Starter list

`add_starter_sources` adds Himalayas, Amazon and 112 company boards. Each one was read with the real collector, except Microsoft, which was refusing requests after testing. All but Groww, American Express and Warner Bros. Discovery had software jobs in India at the time. Running the command again adds what is missing and changes nothing else. A board that stops working shows its error in Settings, where it can be paused.

## Career sites of large companies

- **Workday** offers its own location filter. The collector picks the values that match the source's locations, because many jobs are listed only as "2 Locations". Accenture has over 2,000 jobs in India, so only the first 200 results for "software engineer" are read.
- **Eightfold** (Microsoft, Qualcomm) refuses more than about five requests in a short time. Each collection reads the 20 newest results for "software engineer" and three descriptions, so jobs build up over several collections. Jobs without a description have rough match scores.
- These addresses are not documented, so a company may change them. The source then shows an error in Settings and its jobs stay.

## LinkedIn job alerts

**Import LinkedIn alerts** on the All Jobs page reads LinkedIn's alert emails from the last 14 days in the connected Gmail account. It needs permission to read mail; see [outreach](OUTREACH.md#reading-job-alerts).

- It searches only for emails from `jobalerts-noreply@linkedin.com`, at most 40 at a time, and never contacts LinkedIn.
- Each email lists only a few jobs, often six, even when its subject says 40. Alerts with narrower searches or sent daily bring more of them.
- An email gives the title, company, location and work mode, but no description, so match scores are rough. Saving the same link again through **Save a job** adds the description.
- Jobs already known are left unchanged. A job with the same title on the company's own board is not repeated.
- Links are shortened to the job's number, because the originals can sign in to the user's account. Emails are not stored.
- Jobs leave All Jobs after 45 days. If LinkedIn changes the email's layout, the import reports emails it could not read.

## Jobs saved by hand

**Save a job** on the All Jobs page takes a job from LinkedIn, Naukri or any other site. The page also offers a bookmark that fills in the form. It runs only when clicked, and takes the page's link, its title and the text the user selected. The app itself never opens LinkedIn or Naukri.

- The job is tracked as Saved, and gets match scores, tailoring and contacts like any other.
- Search details are removed from LinkedIn and Naukri links, so the same job is not stored twice. Saving a link again corrects the job.
- If the link is already known from a company board, that job is kept and only marked Saved.
- Nothing reports when such a job closes, so it leaves All Jobs after 45 days. It stays in Applications.

## How collection works

1. Fetch from the source, with timeouts and a response size limit.
2. Convert each posting to a common format. HTML becomes plain text.
3. Apply the source's title and location filters.
4. Where the list has no descriptions (SmartRecruiters, Workday, Oracle, Eightfold, Rippling), read each job that passed, four at a time. A description is read once, and again only if the title changes.
5. Store new jobs, update known ones and skip duplicates. One bad posting does not stop the rest.
6. For company boards, close jobs that are gone. This is skipped if anything failed, so an outage never hides jobs.
7. Boards too large to read in full (over 1,000 jobs at Workday, over 20 at Eightfold) are read in part. Their jobs are hidden 30 days after they were last seen instead.

## Adding a source type

Write a `Collector` in `backend/integrations/job_sources/`, add it to `COLLECTORS`, add its settings serializer in `apps/jobs/serializers.py`, and add its type to `JobSources.jsx`.
