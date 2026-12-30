# Matching

Every open job is scored against every reviewed resume. The highest score becomes the job's match percentage, and that resume is recommended. No AI is used.

| Part | Default weight | How it is scored |
|---|---|---|
| Technical skills | 40% | Share of the job's skills shown on the resume |
| Job title and role | 20% | How well the title fits the preferred roles in Settings |
| Experience | 15% | Full score inside the stated range; 30 points less for each year short, 15 less for each year over |
| Projects | 10% | How many of the job's skills the resume's projects use |
| Location and work mode | 10% | Fit with preferred cities and work modes. Remote jobs ignore the city |
| Education | 5% | Whether the degree reaches the lowest one mentioned |

Weights can be changed in Settings. If the job says nothing about a part, it gets 50%, except education, where no stated requirement counts as met.

## Skills

- Spellings are unified: ReactJS and React.js are React. The list is in `apps/matching/skills.py`.
- Some skills imply others: Django implies Python, and PostgreSQL implies SQL.
- "Python, Java or Go" is one requirement; knowing one is enough.
- Skills in the job title count three times. Optional ones ("nice to have") count half.
- A skill in the profile but not on the resume earns half credit and is shown separately.
- Skills come from the resume's skill list, experience and projects.

## Roles and experience

- Titles in another field, such as Android or sales, score low.
- When resumes are similar, the one whose skill list starts with the job's main language is preferred.
- If the description gives no years, the title is used: Senior suggests 5+, Lead 7+, Fresher at most 1.
