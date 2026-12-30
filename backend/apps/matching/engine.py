"""Score a job against a resume. Pure functions: no database, network or AI.

Each criterion gives a value from 0 to 1 and a short reason. A criterion the job says
nothing about gets a middle value, so vague listings do not look like perfect matches.
"""

import re
from collections import deque
from dataclasses import dataclass, field

from .skills import LANGUAGES, Mention, canonical_skills, expand, find_mentions, is_specific_term, skills_in_text

DEFAULT_WEIGHTS = {"skills": 40, "role": 20, "experience": 15, "projects": 10, "location": 10, "education": 5}
UNKNOWN = 0.5

TITLE_SKILL_WEIGHT = 3
OPTIONAL_SKILL_WEIGHT = 0.5
PROFILE_ONLY_CREDIT = 0.5

_OPTIONAL = re.compile(r"\b(nice[- ]to[- ]have|good[- ]to[- ]have|preferred|bonus|is a plus|a plus|desirable|optional)\b", re.I)
_ALTERNATIVE_LEAD = re.compile(r"\b(one of|any of|one or more|at least one|such as|e\.g\.?|like)\W*(?:[\w-]+\W+){0,3}$", re.I)
_LIST_GAP = re.compile(r"^[\s,/()&;:]*(?:and/or|or|and)?[\s,/()&]*$", re.I)


# --- Reading a job ------------------------------------------------------


@dataclass
class JobFacts:
    title: str
    location: str = ""
    work_mode: str = ""
    experience_min: float | None = None
    experience_max: float | None = None
    description: str = ""
    # Each requirement is a set of interchangeable skills with a weight.
    requirements: dict[frozenset, float] = field(default_factory=dict)
    main_language: str = ""
    specialties: set[str] = field(default_factory=set)
    degree: int = 0

    def __post_init__(self):
        mentions = find_mentions(self.description)
        self.requirements = _read_requirements(self.title, self.description, mentions)
        self.main_language = _main_language(self.title, mentions)
        self.specialties = specialties(self.title)
        self.degree = _required_degree(self.description)


def _read_requirements(title, description, mentions):
    weights = {}

    def add(skills, weight):
        key = frozenset(skills)
        weights[key] = max(weights.get(key, 0), weight)

    for skill in skills_in_text(title):
        add([skill], TITLE_SKILL_WEIGHT)

    optional_section, line_start = False, 0
    remaining = deque(mentions)
    for line in description.split("\n"):
        line_end = line_start + len(line)
        in_line = []
        while remaining and remaining[0].start < line_end:
            mention = remaining.popleft()
            if mention.end <= line_end:
                in_line.append(Mention(mention.skill, mention.start - line_start, mention.end - line_start))
        line_start = line_end + 1

        is_heading = bool(line) and not line.startswith("•") and len(line) < 60 and not line.endswith((".", ","))
        optional_line = bool(_OPTIONAL.search(line))
        if is_heading:
            optional_section = optional_line
        weight = OPTIONAL_SKILL_WEIGHT if optional_section or optional_line else 1
        for group in _group_mentions(line, in_line):
            add(group, weight)

    # "Python" on its own is stricter than "Python or Java", so it replaces it.
    single = {skill for group in weights if len(group) == 1 for skill in group}
    return {group: weight for group, weight in weights.items() if len(group) == 1 or not group & single}


def _group_mentions(line, mentions):
    """Split a line into requirements; "Java, Python or Go" is one, "Java, Docker" is two."""
    chains, previous = [], None
    for mention in mentions:
        gap = line[previous.end : mention.start] if previous else None
        if previous and mention.start < previous.end:
            chains[-1][0].append(mention.skill)
        elif previous and _LIST_GAP.match(gap):
            chains[-1][0].append(mention.skill)
            chains[-1][1] = chains[-1][1] or bool(re.search(r"\bor\b|/", gap, re.I))
        else:
            chains.append([[mention.skill], bool(_ALTERNATIVE_LEAD.search(line[: mention.start]))])
        if not previous or mention.end > previous.end:
            previous = mention
    for skills, is_alternative in chains:
        if is_alternative:
            yield set(skills)
        else:
            yield from ({skill} for skill in skills)


def _main_language(title, mentions):
    in_title = [m.skill for m in find_mentions(title) if m.skill in LANGUAGES]
    if in_title:
        return in_title[0]
    counts = {}
    for mention in mentions:
        # Frameworks count towards their language, so Django counts for Python.
        for skill in expand({mention.skill}) & LANGUAGES.keys():
            counts[skill] = counts.get(skill, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: -item[1])
    # A tie means there is no main language.
    return ranked[0][0] if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]) else ""


# --- Roles ---------------------------------------------------------------

_SPECIALTIES = {
    "backend": r"back[\s-]?end|server[- ]side|api",
    "frontend": r"front[\s-]?end|ui|web developer",
    "fullstack": r"full[\s-]?stack|mern|mean",
    "data": r"data (?:engineer|scientist|analyst|platform)|etl|bi|analytics|big data|database|dba",
    "ai": r"ai|ml|machine learning|llm|nlp|genai|computer vision|deep learning|agentic",
    "devops": r"devops|sre|site reliability|infrastructure|platform engineer|cloud engineer|devsecops|systems? engineer",
    "qa": r"qa|sdet|test|testing|tester|quality|automation engineer",
    "mobile": r"android|ios|mobile|flutter|react native",
    "security": r"security|appsec|penetration",
    "sales": r"sales|solutions? (?:engineer|architect|consultant)|customer|pre-?sales|account|forward deployed|fde|support",
    "management": r"manager|director|head|vp|scrum",
    "embedded": r"embedded|firmware|hardware|asic|fpga|electrical|mechanical|civil|network engineer",
    "enterprise": r"sap|salesforce|servicenow|dynamics|oracle|mulesoft|sharepoint|workday|cms|wordpress|shopify",
    "design": r"designer|ux",
}
_SPECIALTY_RE = {name: re.compile(rf"\b(?:{pattern})\b", re.I) for name, pattern in _SPECIALTIES.items()}
_SOFTWARE = re.compile(r"\b(software|developer|engineer|programmer|sde|swe|coder)\b", re.I)
_RELATED = {
    "backend": {"fullstack"}, "fullstack": {"backend", "frontend"}, "frontend": {"fullstack"},
    "ai": {"data"}, "data": {"ai"},
}  # fmt: skip


def specialties(text):
    found = {name for name, regex in _SPECIALTY_RE.items() if regex.search(text)}
    return found | {skill for skill in skills_in_text(text) if skill in LANGUAGES}


def score_role(job, candidate):
    wanted, wants_general = set(), False
    for role in candidate.roles:
        found = specialties(role)
        wanted |= found
        wants_general = wants_general or (not found and bool(_SOFTWARE.search(role)))
    if not wanted and not wants_general:
        return UNKNOWN, "Add preferred roles in Settings to compare job titles."

    matched = job.specialties & wanted
    others = job.specialties - wanted
    related = {s for s in others if _RELATED.get(s, set()) & wanted}
    if not _SOFTWARE.search(job.title) and not matched:
        value, reason = 0.2, "The title does not look like one of your preferred roles."
    elif not job.specialties:
        value = 1 if wants_general else 0.7
        reason = "The title is a general software role."
    elif matched and not others - related:
        value, reason = 1, "The title fits your preferred roles."
    elif matched:
        value, reason = 0.6, f"The title partly fits your roles, but also covers {_names(others - related)}."
    elif related and related == others:
        value, reason = 0.7, "The title is close to your preferred roles."
    else:
        value, reason = 0.15, f"The title is for {_names(others)}, which is not in your preferred roles."

    # Between similar resumes, prefer the one that leads with the job's main language.
    if job.main_language and candidate.lead_language and job.main_language in candidate.skills:
        if job.main_language == candidate.lead_language:
            reason += f" This resume leads with {job.main_language}, the job's main language."
        else:
            value *= 0.85
            reason += f" The job focuses on {job.main_language}, but this resume leads with {candidate.lead_language}."
    return value, reason


_LABELS = {"ai": "AI", "qa": "QA", "devops": "DevOps", "fullstack": "full stack", "enterprise": "a specific business platform"}


def _names(items):
    return ", ".join(sorted(_LABELS.get(item, item) for item in items))


# --- Candidate -----------------------------------------------------------


@dataclass
class Candidate:
    """One resume combined with the user's profile and preferences."""

    skills: set[str]
    custom_terms: set[str]
    profile_skills: set[str]
    project_skills: set[str]
    lead_language: str
    degree: int
    years: float | None
    roles: list[str]
    locations: list[str]
    work_modes: list[str]


def read_candidate(resume_data, *, years=None, roles=(), locations=(), work_modes=(), profile_skills=()):
    skills, custom, lead = set(), set(), ""
    for item in resume_data.get("skills", []):
        known = canonical_skills(item)
        skills |= known
        lead = lead or next((s for s in LANGUAGES if s in known), "")
        if not known and is_specific_term(item):
            custom.add(item.strip())

    projects = resume_data.get("projects", [])
    project_skills = {s for p in projects for item in p.get("technologies", []) for s in canonical_skills(item)}
    project_skills |= skills_in_text("\n".join("\n".join([p.get("name", ""), *p.get("description", [])]) for p in projects))
    jobs = resume_data.get("experience", [])
    skills |= project_skills
    skills |= skills_in_text("\n".join("\n".join([j.get("title", ""), *j.get("description", [])]) for j in jobs))
    skills = expand(skills)

    in_profile = {s for item in profile_skills for s in canonical_skills(item)}
    education = resume_data.get("education", [])
    return Candidate(
        skills=skills,
        custom_terms=custom,
        profile_skills=expand(in_profile) - skills,
        project_skills=expand(project_skills),
        lead_language=lead,
        degree=max((_degree_held(e.get("degree", "")) for e in education), default=0),
        years=float(years) if years is not None else None,
        roles=list(roles) or [j["title"] for j in jobs if j.get("title")],
        locations=list(locations),
        work_modes=list(work_modes),
    )


# --- Criteria ------------------------------------------------------------


@dataclass
class SkillResult:
    value: float
    matching: list[str]
    missing: list[str]
    profile_only: list[str]
    reason: str


def score_skills(job, candidate):
    matching, missing, profile_only = {}, {}, {}
    earned = total = 0
    for group, weight in job.requirements.items():
        total += weight
        if have := group & candidate.skills:
            earned += weight
            _keep_max(matching, have, weight)
        elif have := group & candidate.profile_skills:
            earned += weight * PROFILE_ONLY_CREDIT
            _keep_max(profile_only, have, weight)
        else:
            _keep_max(missing, group, weight)

    # Skills on the resume that this program does not know still count when the job names them.
    for term in candidate.custom_terms:
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", f"{job.title}\n{job.description}", re.I):
            earned += 1
            total += 1
            matching[term] = 1

    # The extra half point out of one keeps one lucky match from scoring 100%.
    value = (earned + UNKNOWN) / (total + 1)
    if not total:
        reason = "The job does not name specific technical skills."
    else:
        count = len(matching) + len(missing) + len(profile_only)
        reason = f"Your resume shows {len(matching)} of {count} skills found in this job."
    return SkillResult(value, _ranked(matching), _ranked(missing), _ranked(profile_only), reason)


def _keep_max(target, skills, weight):
    for skill in skills:
        target[skill] = max(target.get(skill, 0), weight)


def _ranked(weights):
    return sorted(weights, key=lambda skill: (-weights[skill], skill.lower()))


_SENIORITY = [
    (re.compile(r"\b(principal|distinguished|architect|director|head)\b", re.I), 10, None),
    (re.compile(r"\b(staff|iv|v)\b", re.I), 8, None),
    (re.compile(r"\b(lead|manager)\b", re.I), 7, None),
    (re.compile(r"\b(senior|sr|iii)\b", re.I), 5, None),
    (re.compile(r"\b(intern|internship|fresher|trainee|graduate)\b", re.I), 0, 1),
    (re.compile(r"\b(junior|jr|associate|entry[- ]level)\b", re.I), 0, 3),
]


def score_experience(job, candidate):
    low, high, source = job.experience_min, job.experience_max, "The job asks for"
    if low is None:
        level = next(((lo, hi) for regex, lo, hi in _SENIORITY if regex.search(job.title)), None)
        if level is None:
            return UNKNOWN, "The job does not state the experience needed."
        (low, high), source = level, "The title suggests"
    needed = f"{low:g}+ years" if high is None else f"{low:g}–{high:g} years"
    if candidate.years is None:
        return UNKNOWN, f"{source} {needed}. Add your experience in Settings to compare."
    reason = f"{source} {needed}; you have {candidate.years:g}."
    if candidate.years < low:
        return max(0, 1 - 0.3 * (low - candidate.years)), reason
    if high is not None and candidate.years > high:
        return max(0.3, 1 - 0.15 * (candidate.years - high)), reason
    return 1, reason


def score_projects(job, candidate):
    if not candidate.project_skills:
        return 0, "This resume has no projects with recognizable technologies."
    if not job.requirements:
        return UNKNOWN, "The job does not name skills to compare with your projects."
    used = [group & candidate.project_skills for group in job.requirements if group & candidate.project_skills]
    value = min(1, len(used) / min(4, len(job.requirements)))
    if not used:
        return 0, "Your projects do not use the skills in this job."
    names = sorted({skill for group in used for skill in group}, key=str.lower)
    return value, f"Your projects use {', '.join(names[:5])}."


_CITY_ALIASES = [{"bangalore", "bengaluru"}, {"gurgaon", "gurugram"}, {"mumbai", "bombay"}, {"delhi", "new delhi", "ncr"}]
_MODE_NAMES = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}


def place_names(place):
    place = place.strip().lower()
    return next((aliases for aliases in _CITY_ALIASES if place in aliases), {place})


def score_location(job, candidate):
    if not candidate.locations and not candidate.work_modes:
        return UNKNOWN, "Add preferred locations and work modes in Settings to compare."
    mode_fits = not job.work_mode or not candidate.work_modes or job.work_mode in candidate.work_modes
    if job.work_mode == "remote":
        return (1, "Remote work fits your preferences.") if mode_fits else (0.2, "The job is remote, which you did not choose.")

    location = job.location.lower()
    place_fits = not candidate.locations or any(
        re.search(rf"\b{re.escape(name)}\b", location) for place in candidate.locations for name in place_names(place)
    )
    place = job.location or "The location"
    if not job.location:
        return UNKNOWN, "The job does not state a location."
    if place_fits and mode_fits:
        return 1, f"{place} fits your preferences."
    if place_fits:
        return 0.4, f"{place} fits, but {_MODE_NAMES[job.work_mode].lower()} work does not."
    if location.strip() == "india":
        return 0.6, "The job is in India, but no city is given."
    return (0.2 if mode_fits else 0), f"{place} is not one of your preferred locations."


_DEGREE_LEVELS = [
    (4, re.compile(r"\b(ph\.?\s?d|doctorate)\b", re.I)),
    (3, re.compile(r"\bmaster[’']?s\b|\bmaster of\b|\bm\.?\s?tech\b|\bm\.?sc\b|\bmca\b|\bmba\b|\bM\.E\b", re.I)),
    (2, re.compile(r"\bbachelor[’']?s?\b|\bb\.?\s?tech\b|\bb\.e\b|\bb\.?sc\b|\bbca\b|\bBE/|\bundergraduate degree\b|\bdegree in\b", re.I)),
    (1, re.compile(r"\bdiploma\b", re.I)),
]
_DEGREE_NAMES = {1: "a diploma", 2: "a bachelor's degree", 3: "a master's degree", 4: "a doctorate"}


def _degree_held(text):
    return next((level for level, regex in _DEGREE_LEVELS if regex.search(text)), 0)


def _required_degree(description):
    """The lowest level mentioned, since jobs list higher degrees as alternatives."""
    return min((level for level, regex in _DEGREE_LEVELS if regex.search(description)), default=0)


def score_education(job, candidate):
    if not job.degree:
        return 1, "The job does not ask for a degree."
    asked = f"The job mentions {_DEGREE_NAMES[job.degree]}"
    if not candidate.degree:
        return UNKNOWN, f"{asked}. No degree was recognized on this resume."
    if candidate.degree >= job.degree:
        return 1, f"{asked}, and you have {_DEGREE_NAMES[candidate.degree]}."
    return 0.4, f"{asked}; your resume shows {_DEGREE_NAMES[candidate.degree]}."


# --- Total ---------------------------------------------------------------


@dataclass
class MatchResult:
    score: float
    breakdown: dict
    matching: list[str]
    missing: list[str]
    profile_only: list[str]
    explanation: str


def score_match(job, candidate, weights=None):
    weights = weights or DEFAULT_WEIGHTS
    skills = score_skills(job, candidate)
    results = {
        "skills": (skills.value, skills.reason),
        "role": score_role(job, candidate),
        "experience": score_experience(job, candidate),
        "projects": score_projects(job, candidate),
        "location": score_location(job, candidate),
        "education": score_education(job, candidate),
    }
    total = sum(weights[name] for name in results)
    score = 100 * sum(weights[name] * value for name, (value, _) in results.items()) / total
    breakdown = {
        name: {"score": round(value * 100), "weight": weights[name], "reason": reason}
        for name, (value, reason) in results.items()
    }
    explanation = " ".join(results[name][1] for name in ("skills", "role", "experience", "location"))
    return MatchResult(round(score, 2), breakdown, skills.matching, skills.missing, skills.profile_only, explanation)
