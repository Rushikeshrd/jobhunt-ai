"""Check that text uses only facts found in the source resume.

These checks catch new numbers, technologies, names and claims. They cannot prove
that a sentence means the same thing, so the user still reviews every change.
"""

import re

from apps.matching.skills import expand, skills_in_text

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# A number with what it measures: "10 years" is not supported by "10 services", nor "10+" by "10".
_FIGURE = re.compile(
    r"(\d+(?:[.,]\d+)*)(\+?)[\s-]*(%|percent|(?:years?|yrs?|months?|weeks?|days?|hours?|minutes?|seconds?|ms|k|x)\b)?",
    re.I,
)
_UNITS = {"percent": "%", "yr": "years", "yrs": "years"} | {
    unit: f"{unit}s" for unit in ("year", "month", "week", "day", "hour", "minute", "second")
}
_NUMBER_WORD = re.compile(
    r"\b(dozens?|hundreds?|thousands?|millions?|billions?|"
    r"half|double[ds]?|tripled?)\b", re.I
)  # fmt: skip
_SMALL_NUMBERS = {
    word: str(number)
    for number, word in enumerate("two three four five six seven eight nine ten eleven twelve".split(), start=2)
}
_SMALL_NUMBER = re.compile(rf"\b({'|'.join(_SMALL_NUMBERS)})\b", re.I)
# Claims of rank, scale or quality, as word stems.
_CLAIM = re.compile(
    r"\b(led|leads?|leading|leadership|manag|mentor|supervis|spearhead|architected|pioneer|founded|award|certified|"
    r"expert|senior|principal|proven|extensive|deep|advanced|enterprise|large-scale|high-traffic|mission-critical|"
    r"industry-leading|world-class|best-in-class|award-winning|end-to-end|single-handed|revenue|customers|clients)\w*",
    re.I,
)
_WORD = re.compile(r"[A-Za-z][\w+#.&'’/-]*")


def _words(text):
    return {part for word in _WORD.findall(text.lower()) for part in re.split(r"[/.&'’-]", word) if part}


def _digits(text):
    """Write "three years" as "3 years", so both forms count as the same fact."""
    return _SMALL_NUMBER.sub(lambda match: _SMALL_NUMBERS[match.group().lower()], text)


def _figures(text):
    figures = set()
    for number, plus, unit in _FIGURE.findall(_digits(text)):
        unit = unit.lower()
        unit = _UNITS.get(unit, unit)
        figures.add(f"{number}%" if unit == "%" else f"{number} {unit}".strip())
        if plus:
            figures.add(f"{number}+")
    return figures


def find_unsupported(text, source, allowed_skills=frozenset()):
    """Facts in `text` that `source` does not contain, as short descriptions."""
    problems = []
    if numbers := _figures(text) - _figures(source):
        problems.append(f"adds the number {', '.join(sorted(numbers))}")
    source_lower = source.lower()
    if words := {m.group().lower() for m in _NUMBER_WORD.finditer(text)} - {
        m.group().lower() for m in _NUMBER_WORD.finditer(source)
    }:
        problems.append(f"adds the amount “{', '.join(sorted(words))}”")
    supported = expand(skills_in_text(source)) | set(allowed_skills)
    if skills := skills_in_text(text) - supported:
        problems.append(f"adds {', '.join(sorted(skills))}")
    if claims := {m.group().lower() for m in _CLAIM.finditer(text) if m.group(1).lower() not in source_lower}:
        problems.append(f"adds the claim “{', '.join(sorted(claims))}”")
    reported = {word for skill in skills for word in _words(skill)}
    if names := {name for name in _new_names(text, source, supported) if not _words(name) <= reported}:
        problems.append(f"adds the name {', '.join(sorted(names))}")
    return problems


def _new_names(text, source, supported):
    known = _words(source) | {word for skill in supported for word in _words(skill)}
    found = set()
    for match in _WORD.finditer(text):
        word = match.group().rstrip(".'’-/&")
        starts_sentence = not text[: match.start()].strip() or text[: match.start()].rstrip()[-1] in ".!?:•"
        for part in re.split(r"[/&-]", word):  # In "Python-based" only "Python" is a name.
            # An ordinary capitalized word may start a sentence; "AWS" or "GraphQL" is always a name.
            letters = part[1:] if starts_sentence and word.startswith(part) else part
            if any(c.isupper() for c in letters) and not _words(part) <= known:
                found.add(word)
    return found


def check_rewrite(new, old):
    """Problems that make an AI rewrite of one bullet unusable."""
    problems = find_unsupported(new, old)
    if dropped := set(_NUMBER.findall(_digits(old))) - set(_NUMBER.findall(_digits(new))):
        problems.append(f"drops the figure {', '.join(sorted(dropped))}")
    if len(new) > len(old) * 1.5 + 40:
        problems.append("is much longer than the original")
    return problems


def resume_text(data):
    """All resume facts as text, without contact details."""
    parts = [data["summary"], *data["skills"], *data["certifications"], *data["achievements"], data["other"]]
    for section in ("experience", "education", "projects"):
        for item in data[section]:
            for value in item.values():
                parts += value if isinstance(value, list) else [value]
    return "\n".join(part for part in parts if part)
