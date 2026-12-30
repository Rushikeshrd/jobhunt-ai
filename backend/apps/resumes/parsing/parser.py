"""Rule-based resume parsing.

Only copies text found in the resume; nothing is inferred. Results are a starting
point that the user corrects, so unrecognized text goes to "other" instead of being dropped.
"""

import re

from .extract import BULLET

SECTION_HEADINGS = {
    "summary": ["summary", "professional summary", "career summary", "profile summary", "executive summary",
                "profile", "professional profile", "about", "about me", "objective", "career objective"],
    "skills": ["skills", "technical skills", "key skills", "core skills", "skills summary", "skill set",
               "technical expertise", "technologies", "core competencies", "technical proficiencies",
               "skills and tools", "skills and technologies", "tools and technologies"],
    "experience": ["experience", "work experience", "professional experience", "employment history", "employment",
                   "work history", "career history", "internships", "internship", "internship experience",
                   "experience and internships", "relevant experience"],
    "education": ["education", "academic background", "academic qualifications", "educational qualifications",
                  "academics", "qualifications", "academic details", "education and training"],
    "projects": ["projects", "personal projects", "academic projects", "key projects", "notable projects",
                 "project experience", "selected projects", "side projects"],
    "certifications": ["certifications", "certificates", "certification", "licenses and certifications",
                       "courses and certifications", "certifications and courses", "courses", "training"],
    "achievements": ["achievements", "awards", "accomplishments", "honors", "awards and achievements",
                     "achievements and awards", "honors and awards", "key achievements"],
    "other": ["languages", "interests", "hobbies", "hobbies and interests", "publications", "references",
              "volunteering", "volunteer experience", "extracurricular activities", "activities",
              "personal details", "personal information", "declaration", "strengths", "additional information",
              "positions of responsibility", "leadership"],
}


def _heading_key(text):
    return re.sub(r"[^a-z]", "", text.lower().replace("&", "and"))


_HEADINGS = {_heading_key(name): section for section, names in SECTION_HEADINGS.items() for name in names}

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATE = rf"(?:{_MONTH}[\s,'’]*\d{{2,4}}|\d{{1,2}}[/.]\d{{4}}|(?:19|20)\d{{2}})"
_DATE_RANGE = re.compile(
    rf"[(\[]?\s*\b({_DATE})\s*(?:-|–|—|\bto\b|\buntil\b)\s*({_DATE}|present|current|now|till date|ongoing|today)\b\s*[)\]]?",
    re.I,
)
_SINGLE_DATE = re.compile(rf"[(\[]?\s*\b({_MONTH}[\s,'’]*\d{{4}}|(?:19|20)\d{{2}})\b\s*[)\]]?", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w/])\+?\(?\d[\d\s().-]{7,16}\d(?!\w)")
_URL = re.compile(r"(?:https?://|www\.)[^\s|,;<>]+|\b(?:linkedin\.com|github\.com)/[^\s|,;<>]+", re.I)
_TITLE = re.compile(
    r"\b(engineer|developer|intern|manager|analyst|architect|consultant|lead|programmer|designer|scientist|"
    r"administrator|specialist|associate|trainee|tester|director|officer|head|freelancer?|coordinator|sde|swe|devops)\b",
    re.I,
)
_DEGREE = re.compile(
    r"\b(b\.?\s?tech|m\.?\s?tech|b\.?\s?e\b|m\.?\s?e\b|b\.?\s?sc|m\.?\s?sc|b\.?c\.?a|m\.?c\.?a|b\.?\s?com|mba|bba|"
    r"ph\.?\s?d|bachelor\S*|master\S*|diploma|associate degree|hsc|ssc|class (?:x|xii|10|12)|10th|12th|"
    r"higher secondary|senior secondary|secondary)(?!\w)",
    re.I,
)
_INSTITUTION = re.compile(r"\b(university|college|institute|school|academy|polytechnic|vidyalaya|iit|nit|iiit)\b", re.I)
_TECH_LINE = re.compile(r"^(?:tech(?:nologies|nology)?(?: stack)?|tech stack|tools|built with|stack)(?: used)?\s*[:–-]\s*(.+)$", re.I)


def empty_resume():
    return {
        "contact": {"name": "", "email": "", "phone": "", "location": "", "links": []},
        "summary": "",
        "skills": [],
        "experience": [],
        "education": [],
        "projects": [],
        "certifications": [],
        "achievements": [],
        "other": "",
    }


def parse_resume(extracted):
    sections = _split_sections(extracted.lines)
    result = empty_resume()
    result["contact"] = _parse_contact(sections["header"], extracted)
    result["summary"] = " ".join(_plain(line) for line in sections["summary"])
    result["skills"] = _parse_skills(sections["skills"])
    result["experience"] = _parse_experience(sections["experience"])
    result["education"] = _parse_education(sections["education"])
    result["projects"] = _parse_projects(sections["projects"])
    result["certifications"] = [_plain(line) for line in sections["certifications"]]
    result["achievements"] = [_plain(line) for line in sections["achievements"]]
    result["other"] = "\n".join(line.replace("\t", "  ") for line in sections["other"])
    return result


def _split_sections(lines):
    sections = {name: [] for name in ["header", *SECTION_HEADINGS]}
    current = "header"
    for line in lines:
        section = None if line.startswith(BULLET) or len(line) > 60 else _HEADINGS.get(_heading_key(line))
        if section:
            current = section
            if section == "other":
                sections["other"].append(line)
        else:
            sections[current].append(line)
    return sections


def _plain(line):
    return line.removeprefix(BULLET).replace("\t", " ").strip()


def _strip_edges(text):
    return text.strip(" \t|,;:–—-•·")


def _parse_contact(header, extracted):
    text = extracted.text
    contact = empty_resume()["contact"]
    if match := _EMAIL.search(text):
        contact["email"] = match.group()
    phone_text = _URL.sub(" ", "\n".join(header) or text)
    for match in _PHONE.finditer(phone_text):
        if 9 <= len(re.sub(r"\D", "", match.group())) <= 15 and not _DATE_RANGE.search(match.group()):
            contact["phone"] = match.group().strip()
            break

    seen = set()
    for link in [*extracted.links, *(m.group().rstrip(".)") for m in _URL.finditer("\n".join(header)))]:
        key = re.sub(r"^(https?://)?(www\.)?", "", link.lower()).rstrip("/")
        if key not in seen and not link.lower().startswith(("mailto:", "tel:")):
            seen.add(key)
            contact["links"].append(link)

    for line in header[:5]:
        name = _strip_edges(re.split(r"[\t|]", line)[0])
        if re.fullmatch(r"[^\W\d_][^\d@/:|]*", name) and 1 < len(name.split()) <= 5 and not _TITLE.search(name):
            contact["name"] = name
            break

    for line in header:
        for part in re.split(r"[\t|•·]", line):
            part = _strip_edges(re.sub(r"^\W*(?:location|address)\s*:", "", part, flags=re.I))
            if re.fullmatch(r"[^\W\d_][\w .'-]+(?:, ?[\w .'-]+){1,3}", part) and part != contact["name"]:
                if len(part) <= 60 and not _TITLE.search(part):
                    contact["location"] = part
                    return contact
    return contact


def _split_list(text):
    """Split on separators, but not on commas inside parentheses."""
    items, depth, current = [], 0, ""
    for char in text:
        depth += (char == "(") - (char == ")" and depth > 0)
        if char in ",;|•·\t" and depth == 0:
            items.append(current)
            current = ""
        else:
            current += char
    return [item for item in (part.strip(" .") if part.strip() != ".NET" else ".NET" for part in [*items, current]) if item]


def _parse_skills(lines):
    skills = {}
    for line in lines:
        text = line.removeprefix(BULLET)
        # Drop a group label such as "Databases: PostgreSQL, MySQL".
        label, colon, rest = text.partition(":")
        if colon and len(label.split()) <= 5:
            text = rest
        for item in _split_list(text):
            skills.setdefault(item.casefold(), item)
    return list(skills.values())


def _take_dates(line, allow_single=False):
    """Return (line without dates, start, end)."""
    if match := _DATE_RANGE.search(line):
        return line[: match.start()] + "\t" + line[match.end() :], match.group(1), match.group(2)
    if allow_single and (match := _SINGLE_DATE.search(line)):
        return line[: match.start()] + "\t" + line[match.end() :], "", match.group(1)
    return line, "", ""


def _header_parts(line):
    parts = [_strip_edges(p) for p in re.split(r"\t|\s\|\s|\s[–—-]\s|\s·\s", line)]
    parts = [p for p in parts if p]
    if len(parts) == 1 and _TITLE.search(parts[0]):
        parts = re.split(r"\s+at\s+|\s*@\s*|,\s+", parts[0], maxsplit=2)
    return parts


def _is_header_like(line):
    return not line.startswith(BULLET) and len(line) <= 100 and not line.endswith(".")


def _fill_job(entry, parts):
    parts = list(parts)
    # Find the title by its wording first; the remaining parts are company, then location.
    if not entry["title"] and (title := next((p for p in parts if _TITLE.search(p)), "")):
        entry["title"] = title
        parts.remove(title)
    for part in parts:
        if not entry["company"]:
            entry["company"] = part
        elif not entry["location"]:
            entry["location"] = part
        else:
            entry["description"].append(part)


def _parse_experience(lines):
    entries, body = [], []  # `body` holds lines not yet claimed by an entry's header.

    def close():
        if entries:
            entries[-1]["description"] += [_plain(line) for line in body]
        elif body:
            # Text before the first dated job: keep it visible for the user to sort out.
            entries.append(_new_job(description=[_plain(line) for line in body]))
        body.clear()

    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        rest, start, end = _take_dates(line)
        if not start or line.startswith(BULLET) or len(line) > 140:
            body.append(line)
            continue

        parts = _header_parts(rest)
        has_title = any(_TITLE.search(p) for p in parts)
        wanted = 2 if not parts else 1 if len(parts) == 1 or not has_title else 0
        before = []
        # After a header such as "Company | dates" the title may follow instead of precede.
        while body and len(before) < wanted and _is_header_like(body[-1]):
            before.insert(0, body.pop())
        close()
        entry = _new_job(start_date=start, end_date=end)
        entries.append(entry)
        _fill_job(entry, [p for text in before for p in _header_parts(text)] + parts)
        if not entry["title"] or not entry["company"]:
            if index < len(lines) and _is_header_like(lines[index]) and not _take_dates(lines[index])[1]:
                _fill_job(entry, _header_parts(lines[index]))
                index += 1
    close()
    return entries


def _new_job(**values):
    return {"title": "", "company": "", "location": "", "start_date": "", "end_date": "", "description": []} | values


def _parse_education(lines):
    entries = []

    def current():
        if not entries:
            entries.append({"degree": "", "institution": "", "start_date": "", "end_date": "", "details": []})
        return entries[-1]

    for line in lines:
        rest, start, end = _take_dates(_plain_keep_tabs(line), allow_single=True)
        parts = [p for p in (_strip_edges(p) for p in re.split(r"\t|\s\|\s|\s[–—]\s", rest)) if p]
        degree = next((p for p in parts if _DEGREE.search(p)), "")
        school = next((p for p in parts if p != degree and _INSTITUTION.search(p)), "")
        if entries and ((degree and entries[-1]["degree"]) or (school and entries[-1]["institution"])):
            entries.append({"degree": "", "institution": "", "start_date": "", "end_date": "", "details": []})
        entry = current()
        entry["degree"] = entry["degree"] or degree
        entry["institution"] = entry["institution"] or school
        if end and not entry["end_date"]:
            entry["start_date"], entry["end_date"] = start, end
        elif end:
            parts.append(" - ".join(filter(None, [start, end])))
        entry["details"] += [p for p in parts if p not in (degree, school)]
    return entries


def _plain_keep_tabs(line):
    return line.removeprefix(BULLET)


def _parse_projects(lines):
    entries = []
    for position, line in enumerate(lines):
        text = _plain_keep_tabs(line)
        if match := _TECH_LINE.match(text):
            if entries:
                entries[-1]["technologies"] += _split_list(match.group(1))
                continue
        following = lines[position + 1] if position + 1 < len(lines) else ""
        is_name = _is_header_like(line) and (
            not entries or following.startswith(BULLET) or bool(_TECH_LINE.match(_plain_keep_tabs(following)))
        )
        if is_name:
            link = _URL.search(text)
            text = _URL.sub(" ", text)
            text, start, end = _take_dates(text)
            parts = [p for p in (_strip_edges(p) for p in re.split(r"\t|\s*\|\s*", text)) if p]
            technologies = [t for p in parts[1:] if "," in p for t in _split_list(p)]
            extra = [p for p in parts[1:] if "," not in p]
            dates = " - ".join(filter(None, [start, end]))
            entries.append(
                {
                    "name": parts[0] if parts else "",
                    "link": link.group() if link else "",
                    "technologies": technologies,
                    "description": extra + ([dates] if dates else []),
                }
            )
        elif entries:
            entries[-1]["description"].append(_plain(line))
        else:
            entries.append({"name": "", "link": "", "technologies": [], "description": [_plain(line)]})
    return entries
