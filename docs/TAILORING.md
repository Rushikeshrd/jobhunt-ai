# Resume tailoring

## Steps

1. Choose a reviewed resume for the job. The recommended one is preselected.
2. A draft is created from a copy of it. The original never changes.
3. Skills, projects and similar lists are reordered so the ones the job asks for come first.
4. If AI is on, it suggests new wording for the summary and bullet points.
5. Review the suggestions, edit the draft and finish it. Finishing asks you to confirm that everything is true, creates the DOCX and PDF, and locks the version.

To change a finished version, use **Edit as new version**. The latest finished version is linked to the job's application and becomes the default email attachment, until an application date is set.

## Match score

Each version shows its own score beside the original resume's, using the same [matching](MATCHING.md) rules. It updates when you save. The score depends on skills, role, experience, projects, location and education, so better wording alone often leaves it unchanged. It is this app's estimate, not an employer's ATS score.

## What cannot change

- Company names, job titles, job locations, employment dates, project names and education are locked. You can remove or reorder entries. If one is wrong, correct it in the original resume and create a new version.
- Missing skills are listed, never added.

## How AI suggestions are checked

The AI returns structured JSON with text only for the summary and existing bullets. Each suggestion is compared with its source text and rejected if it adds a number, amount, skill, name or claim (such as "led" or "senior"), drops a figure, or becomes much longer. Numbers are compared with their units, so "10 years" is not supported by "10 services". Rejected suggestions are shown with the reason, and the original wording is kept.

These rules cannot judge meaning. A suggestion could still overstate your role in ordinary words, so read each one. Your own edits get a similar check, shown as a warning before you finish; you may keep something that is true but new.

## What is sent to Groq

The job title and up to 5,000 characters of its description, plus your summary, matching and missing skills, job titles, employers, and work and project descriptions. Name, email, phone, location and links are not sent, unless you wrote them inside a summary or bullet. Nothing is sent when the AI option is off.

## Settings

| `.env` value | Meaning |
|---|---|
| `AI_PROVIDER` | `groq` |
| `GROQ_API_KEY` | Empty turns AI off |
| `GROQ_MODEL` | Default `openai/gpt-oss-120b`. It must support strict JSON schema output |

To add another provider, implement `AIProvider` in `backend/integrations/ai/` and register it in `get_provider()` and `AI_PROVIDERS`.

## Documents

One single-column template in Calibri without tables or images, so applicant tracking systems can read it. The DOCX is made with python-docx and can be edited in Word. The PDF is drawn separately with PyMuPDF from the same content, so spacing differs slightly between them.
