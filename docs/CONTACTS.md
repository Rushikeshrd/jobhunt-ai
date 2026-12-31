# Contact discovery

Contacts belong to a company, so they appear on every job at that company. HR contacts and employees for referrals are kept in separate lists.

## Steps

1. Open a job and confirm the company's website. Companies with similar names are easy to confuse, so the app never picks one itself. **Suggest** asks Hunter for likely websites.
2. Search for HR contacts or employees. For HR, a shared hiring inbox such as careers@ is the fallback when no person is found.
3. Verify an address that is not confirmed, or add a person you found yourself. With a full name, **Find email** looks up their address.

If nothing is found, a link opens a LinkedIn people search in your browser. The app itself never reads LinkedIn.

## Directory

**Contacts** in the menu lists everyone you have saved, by company, with the date you last emailed them. You can search it, add people at any company, and write an email from there. An email is always about a job, so with several jobs at the company you choose one. If the app has no job from that company, you can save the contact but not write yet.

The job list shows how many contacts you have at each company, and searching again for a company with saved contacts asks first, because it may use credits.

## Verification statuses

| Status | Meaning | Can be emailed |
|---|---|---|
| Verified | The mail server confirmed the address within the last 180 days | Yes |
| Public | Published on a web page, but delivery is not confirmed | Yes |
| Unverified | Guessed from the company's email pattern, or added without a source | Yes, after a warning |
| Invalid | The provider reports that it does not accept mail | No |
| No email | Only a profile or source link is known | No |

The reason is shown under each contact. Many companies' mail servers accept every address, so those addresses cannot be verified. An address you add counts as public only if you link the page that shows it.

An address outside the confirmed website stays unverified, because the person may have changed employer.

## Providers

Set the keys of any of these in `.env` and restart the backend. One is enough.

| Provider | `.env` values | Free plan, checked 2026-12-31 |
|---|---|---|
| [Hunter](https://hunter.io/api-keys) | `HUNTER_API_KEY` | 50 credits a month |
| [Apollo](https://app.apollo.io) | `APOLLO_API_KEY` | None: on 2026-12-31 a Free plan account had no access to the endpoints used here, so a paid plan is needed |
| [Skrapp](https://skrapp.io) | `SKRAPP_API_KEY` | 50 credits a month. Its pricing page lists API integration under Enterprise, but its API documentation describes free-plan access |

They are asked in the order of `CONTACT_PROVIDER_ORDER`. The next one is tried when one fails, has no credits left or finds nobody. Remove a name from the list to stop using it. On a job page you can also choose a single provider, for example to look for more people.

If a provider says that a person has opted out, the lookup stops and no other provider is asked.

| Search | People returned | Credits |
|---|---|---|
| Hunter | Up to 10 | 1, or up to 2 if the shared inbox fallback is used |
| Apollo | Up to 5 | 1 for each email |
| Skrapp | Up to 3 | 1 for each email |

Apollo and Skrapp charge for each email, so searches there are kept small. They do not return shared inboxes or the pages where an address was published.

Apollo does not say when it last checked an address, so its contacts start as unverified. **Verify email** can check them with Hunter or Skrapp. Create the Apollo key under **Settings → Integrations → API Keys**, with access to `mixed_people/api_search`, `people/bulk_match` and `people/match`.

## Hunter credits

| Action | Credits |
|---|---|
| Search HR contacts | 1, or up to 2 if the fallback is used |
| Search employees | 1 |
| Find email | 1 if one is found |
| Verify email | 0.5 |

Hunter's documentation says repeating a search in the same billing period is free, and lists no charge for website suggestions.

Only the company name or website, and for single lookups the person's name or email, are sent to the providers that are asked. Apollo and Skrapp also receive the job titles to look for. Nothing about you or your resumes is.

## Personal data

Contacts are real people. Keep only those you need and contact them individually. If Hunter reports that someone has asked not to have their data processed, a check deletes them from this app.

## Not used

- **Emails inside job postings.** In 165 collected jobs the only address was for disability accommodation requests, which is not meant for applications.
- **Tomba, GetProspect, Snov.io and Prospeo.** On 2026-12-31, signing up to Tomba failed, GetProspect asked for a work email, Snov.io gave free accounts API access only on request, and Prospeo gave none.
- **Reading LinkedIn or company pages automatically.** LinkedIn's terms forbid it.

## Adding a provider

Implement `ContactProvider` in `backend/integrations/contact_discovery/`, then register it in `PROVIDERS` there and in `CONTACT_PROVIDERS` in the settings. Use `judge` to decide the status.
