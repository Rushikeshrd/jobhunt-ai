# Contact discovery

Contacts belong to a company, so they appear on every job at that company. HR contacts and employees for referrals are kept in separate lists.

## Steps

1. Open a job and confirm the company's website. Companies with similar names are easy to confuse, so the app never picks one itself. **Suggest** asks Hunter for likely websites.
2. Search for HR contacts or employees. For HR, a shared hiring inbox such as careers@ is the fallback when no person is found.
3. Verify an address that is not confirmed, or add a person you found yourself. With a full name, **Find email** looks up their address.

If nothing is found, a link opens a LinkedIn people search in your browser. The app itself never reads LinkedIn.

## Verification statuses

| Status | Meaning | Can be emailed |
|---|---|---|
| Verified | The mail server confirmed the address within the last 180 days | Yes |
| Public | Published on a web page, but delivery is not confirmed | Yes |
| Unverified | Guessed from the company's email pattern, or added without a source | No |
| Invalid | Hunter reports that it does not accept mail | No |
| No email | Only a profile or source link is known | No |

The reason is shown under each contact. Many companies' mail servers accept every address, so those addresses cannot be verified. An address you add counts as public only if you link the page that shows it.

## Hunter setup

1. Create a key at https://hunter.io/api-keys.
2. Set `HUNTER_API_KEY` in `.env` and restart the backend.

| Action | Credits |
|---|---|
| Search HR contacts | 1, or up to 2 if the fallback is used |
| Search employees | 1 |
| Find email | 1 if one is found |
| Verify email | 0.5 |

On 2026-12-30 the free plan had 50 credits a month and returned at most 10 results per search. Hunter's documentation says repeating a search in the same billing period is free, and lists no charge for website suggestions.

Only the company name or website, and for single lookups the person's name or email, are sent to Hunter. Nothing about you or your resumes is.

## Personal data

Contacts are real people. Keep only those you need and contact them individually. If someone has asked Hunter not to process their data, a check deletes them from this app.

## Not used

- **Emails inside job postings.** In 165 collected jobs the only address was for disability accommodation requests, which is not meant for applications.
- **Reading LinkedIn or company pages automatically.** LinkedIn's terms forbid it.

## Adding a provider

Implement `ContactProvider` in `backend/integrations/contact_discovery/`, then register it in `PROVIDERS` there and in `CONTACT_PROVIDERS` in the settings.
