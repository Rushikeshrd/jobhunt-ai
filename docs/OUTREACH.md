# Outreach and Gmail

## Steps

1. On a job page, choose **Write email** or **Ask for referral** beside a contact.
2. A draft is written from a template, using your name and the skills on the attached resume that the job asks for. The latest finished tailored resume is attached, or else the recommended original.
3. Edit it, or choose **Write with AI** for new wording.
4. **Review and send** shows the sender, recipient, subject, full text and attachment. Nothing is sent until you confirm there.

Drafts work without Gmail or AI. Everything is listed under Outreach History.

## Rules when sending

- One email to one person at a time, and never to an address known not to work.
- An unverified address can be used without spending a credit to check it. You are warned before sending. If it is wrong, Gmail sends a delivery failure message to your inbox. The app cannot see it, so the email still shows as Sent and the job as HR Contacted or Referral Requested. Choose **Mark as bounced** beside the contact to block the address, and change the job's status yourself if needed. Later searches do not unblock it; **Undo bounced** does.
- Approval covers the exact text shown. If the email changed in another tab, sending is refused.
- Text left in brackets, such as [Company], is refused.
- At most `OUTREACH_DAILY_LIMIT` emails (default 20) in 24 hours.
- If you have already emailed that address, you are told when it happened.
- Statements your resume does not support are listed before you confirm. The check compares words and numbers, not meaning.
- The app never retries by itself. If the connection fails after the email was handed to Gmail, it may have been sent; check your Sent folder before trying again.
- A sent email moves the job to HR Contacted or Referral Requested, unless it is already Applied or later. Sent emails cannot be changed or deleted.

## Following up

**Follow up** appears beside each sent email in Outreach History, on the email itself, and beside the contact.

- It opens a short draft with the first email quoted below it and the same resume attached. You edit and confirm it like any other email, and it counts towards the daily limit.
- It is sent in the same Gmail conversation. With permission to read mail, it also carries the first email's ID, so the recipient's mail program can group them. Without it, they may see a separate email that quotes the first.
- The app does not look for replies, so check Gmail first.
- You are warned if you last wrote less than 4 days ago, have already followed up twice, or the job is no longer listed.
- It is not offered when the address has bounced or changed, or the contact was deleted.
- Write with AI is only for first emails.

## Write with AI

The AI writes only the paragraphs. The app adds the greeting, job link and your name. The text is rejected if it adds a number, skill, name or claim that the attached resume does not show, and it is never saved until you save it.

The job posting, the recipient's job title, and your summary, skills, work history, education and projects are sent to Groq. Your contact details and the recipient's name and email are not.

## Gmail setup

This takes about ten minutes, once. Google sometimes renames these pages.

1. Open https://console.cloud.google.com and create a project.
2. Under **APIs & Services → Library**, enable **Gmail API**.
3. Under **Google Auth Platform**, choose **Get started**. Enter an app name and your email, and choose **External** as the audience.
4. Under **Audience**, add your own Gmail address as a test user.
5. Under **Data Access**, add the scope `https://www.googleapis.com/auth/gmail.send`.
6. Under **Clients**, create a client of type **Web application**, with this exact authorized redirect URI:

   ```text
   http://127.0.0.1:5173/api/gmail/callback/
   ```

7. Copy the client ID and secret into `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then restart the backend.
8. In the app, open **Settings → Gmail → Connect Gmail**. Google warns that the app is not verified, because it is your own project. Continue, and tick the box that allows sending email.
9. Choose **Send test email**. It goes only to your own connected address.

While the project is in **Testing**, Google ends the connection after 7 days and the app asks you to connect again. Publishing the app under **Audience** removes that limit; Google still shows its warning when you connect.

If Google shows `redirect_uri_mismatch`, the address in step 6 is missing or different, such as `localhost` instead of `127.0.0.1` or no final slash. A correction can take a few minutes to work.

## Reading job alerts

Optional. It lets **Import LinkedIn alerts** on the All Jobs page work.

1. In Google Cloud, under **Data Access**, also add the scope `https://www.googleapis.com/auth/gmail.readonly`.
2. In the app, open **Settings → Gmail → Allow reading job alerts**, and tick the box for reading as well as the one for sending.

Google's permission covers the whole mailbox. The app opens only LinkedIn's job alerts, and looks up the ID of an email you follow up on. It cannot change or delete mail. **Disconnect** withdraws both permissions.

## Access and storage

- The app asks to send email and to know which address was connected. It can read mail only if you also allow job alerts.
- Google's long-lived token is stored encrypted, with a key made from `DJANGO_SECRET_KEY`. If that value changes, connect again. Anyone with both `.env` and the database could use it, so protect both.
- **Disconnect** deletes the token and asks Google to withdraw access.

## Settings

| `.env` value                               | Meaning                                        |
| ------------------------------------------ | ---------------------------------------------- |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Empty means emails can be drafted but not sent |
| `GOOGLE_REDIRECT_URI`                      | Must match the client's redirect URI exactly   |
| `OUTREACH_DAILY_LIMIT`                     | Default 20                                     |
