"""Recognize technical skills in text and treat different spellings as one skill."""

import re
from dataclasses import dataclass

# Canonical name -> regex. Patterns ignore case unless the name is in CASE_SENSITIVE,
# which holds words that are also ordinary English ("Go", "Spring", "Express").
LANGUAGES = {
    "Python": r"python\d?",
    "Java": r"java(?:\s?\d+)?|core java|j2ee",
    "JavaScript": r"javascript|js|ecmascript|es6",
    "TypeScript": r"typescript",
    "Go": r"[Gg]olang|(?:(?<=in )|(?<=with )|(?<=or )|(?<=and )|(?<=, )|(?<=/)|(?<=\())Go(?!-|\s+(?:to|beyond|above|live)\b)"
    r"|Go(?=\s*[,/)]|\s+(?:developer|engineer|programming|language|services|backend|or)\b)",
    "C++": r"c\+\+(?:\d+)?",
    "C#": r"c#|c sharp",
    "Ruby": r"ruby(?: on rails)?|rails",
    "PHP": r"php\d?|laravel|symfony",
    "Rust": r"Rust",
    "Kotlin": r"kotlin",
    "Swift": r"Swift|SwiftUI",
    "Scala": r"Scala",
    "Elixir": r"elixir",
    "Perl": r"perl",
}
OTHER_SKILLS = {
    "SQL": r"sql(?!\s+server)|pl/sql",
    "HTML": r"html5?",
    "CSS": r"css3?|sass|scss",
    "Bash": r"bash|shell script(?:s|ing)?",
    # Backend
    "Django": r"django(?!\s*rest(?!ful|\s*api))",
    "Django REST Framework": r"django\s*rest(?:\s*framework|(?!ful|\s*api))|drf",
    "FastAPI": r"fast\s?api",
    "Flask": r"flask",
    "Spring Boot": r"spring\s?boot",
    "Spring": r"Spring(?!\s?[Bb]oot)(?:\s(?:Framework|MVC|Cloud|Security|Data(?:\sJPA)?|WebFlux))?",
    "Hibernate": r"hibernate|jpa",
    "Node.js": r"node\.?\s?js|Node(?=\s*[,/)])",
    "Express": r"[Ee]xpress\.?[Jj][Ss]|(?<!American )(?<!India )Express(?=\s*[,/).]|\s+(?:and|or)\b)",
    "NestJS": r"nest\.?js",
    ".NET": r"(?:asp)?\.net(?:\s?core)?|dotnet",
    "REST APIs": r"REST(?:ful|FUL)?|[Rr]estful|(?:API|api) (?:design|development|integrations?)|(?:Web|web) APIs?",
    "GraphQL": r"graphql",
    "gRPC": r"grpc",
    "WebSockets": r"web\s?sockets?",
    "Microservices": r"micro-?\s?services?",
    "Celery": r"celery",
    "Kafka": r"kafka",
    "RabbitMQ": r"rabbit\s?mq",
    "OAuth": r"oauth2?(?:\.0)?|openid connect|oidc",
    "JWT": r"jwt",
    # Frontend and mobile
    "React": r"[Rr]eact\.?(?:JS|js)|React(?!\s*Native)(?:\s?\d+)?",
    "React Native": r"react[\s-]*native",
    "Next.js": r"next\.?js|(?<=react/)next",
    "Angular": r"angular(?:\.?js)?",
    "Vue": r"vue(?:\.?js)?",
    "Svelte": r"svelte(?:kit)?",
    "Redux": r"redux",
    "Tailwind CSS": r"tailwind(?:\s?css)?",
    "Android": r"android",
    "iOS": r"ios",
    "Flutter": r"flutter",
    # Data stores
    "PostgreSQL": r"postgres(?:ql|\s?sql)?",
    "MySQL": r"my\s?sql",
    "MongoDB": r"mongo\s?db|mongo",
    "Redis": r"redis(?!\s?streams)",
    "Redis Streams": r"redis\s?streams",
    "Oracle Database": r"oracle (?:db|database|sql)|pl/sql",
    "SQL Server": r"(?:ms\s?|microsoft\s)?sql\s?server|mssql",
    "DynamoDB": r"dynamo\s?db",
    "Cassandra": r"cassandra",
    "Elasticsearch": r"elastic\s?search|opensearch",
    "NoSQL": r"no-?sql",
    "Snowflake": r"snowflake",
    "BigQuery": r"big\s?query",
    # Cloud and operations
    "AWS": r"aws|amazon web services|ec2|s3|aws lambda",
    "Azure": r"azure",
    "Google Cloud": r"gcp|google cloud(?: platform)?",
    "Docker": r"docker(?:ized|ised)?|containeri[sz]ation",
    "Kubernetes": r"kubernetes|k8s|eks|gke|aks",
    "Terraform": r"terraform",
    "Ansible": r"ansible",
    "Helm": r"Helm",
    "CI/CD": r"ci\s?/\s?cd|ci-cd|cicd|continuous (?:integration|delivery|deployment)",
    "Jenkins": r"jenkins",
    "GitHub Actions": r"github actions",
    "Git": r"git",
    "GitHub": r"github(?!\s(?:actions|copilot))",
    "GitLab": r"gitlab",
    "Linux": r"linux|unix",
    "NGINX": r"nginx",
    "Systemd": r"systemd",
    "Prometheus": r"prometheus",
    "Grafana": r"grafana",
    "Datadog": r"datadog",
    # Data and AI
    "Machine Learning": r"machine learning|ml(?=\s(?:models?|engineer|pipelines?|systems?))",
    "Deep Learning": r"deep learning",
    "LLMs": r"llms?|large language models?|generative ai|gen\s?ai",
    "RAG": r"RAG|[Rr]etrieval[- ][Aa]ugmented",
    "LangChain": r"lang(?:chain|graph)",
    "PyTorch": r"pytorch",
    "TensorFlow": r"tensorflow",
    "Pandas": r"pandas",
    "NumPy": r"numpy",
    "Spark": r"Spark|PySpark|[Pp]yspark",
    "Airflow": r"airflow",
    "Databricks": r"databricks",
    "Hadoop": r"hadoop",
    # Testing and tools
    "Unit Testing": r"unit[- ]test(?:s|ing)?|tdd|test[- ]driven development",
    "JUnit": r"junit|mockito",
    "Pytest": r"pytest",
    "Selenium": r"selenium",
    "Playwright": r"Playwright",
    "Cypress": r"Cypress",
    "Jest": r"Jest",
    "Postman": r"Postman",
    "Maven": r"Maven",
    "Gradle": r"gradle",
    "Webpack": r"webpack|vite",
    # Platforms
    "Salesforce": r"salesforce|apex(?= (?:class|trigger|code|development))",
    "SAP": r"SAP|ABAP",
    "ServiceNow": r"servicenow",
    "MuleSoft": r"mulesoft",
    "WordPress": r"wordpress",
    # Computer science
    "Data Structures & Algorithms": r"data structures?(?:\s*(?:and|&|,|/)\s*algorithms?)?|dsa",
    "System Design": r"systems? design|(?:high|low)[- ]level design|hld|lld",
    "Design Patterns": r"design patterns?|solid principles",
    "OOP": r"oops?|object[- ]oriented(?: programming| design)?",
    "Distributed Systems": r"distributed (?:systems?|computing|architectures?)",
    "Event-Driven Architecture": r"event[- ]driven",
    "Operating Systems": r"operating systems?(?= (?:concepts|fundamentals|internals)|,)",
    "Computer Networks": r"computer networks?|networking (?:concepts|fundamentals)",
}  # fmt: skip
CASE_SENSITIVE = {
    "Go", "Rust", "Swift", "Scala", "Spring", "Express", "REST APIs", "React", "Helm", "RAG", "Spark", "Playwright",
    "Cypress", "Jest", "Postman", "Maven", "SAP",
}  # fmt: skip
SKILLS = LANGUAGES | OTHER_SKILLS

# Someone with the first skill necessarily has the others.
IMPLIES = {
    "Django": ["Python"], "Django REST Framework": ["Django", "Python", "REST APIs"], "FastAPI": ["Python", "REST APIs"],
    "Flask": ["Python"], "Celery": ["Python"], "Spring Boot": ["Spring", "Java"], "Spring": ["Java"],
    "Hibernate": ["Java"], "Node.js": ["JavaScript"], "Express": ["Node.js", "JavaScript"],
    "NestJS": ["Node.js", "TypeScript", "JavaScript"], "TypeScript": ["JavaScript"], "React": ["JavaScript"],
    "Next.js": ["React", "JavaScript"], "Redux": ["JavaScript"], "Tailwind CSS": ["CSS"], "PostgreSQL": ["SQL"],
    "MySQL": ["SQL"], "SQL Server": ["SQL"], "Oracle Database": ["SQL"], "MongoDB": ["NoSQL"], "DynamoDB": ["NoSQL"],
    "Cassandra": ["NoSQL"], "Redis Streams": ["Redis"], "GitHub": ["Git"], "GitLab": ["Git"],
    "GitHub Actions": ["CI/CD", "Git"], "Jenkins": ["CI/CD"],
}  # fmt: skip


def _compile(pattern, flags):
    return re.compile(rf"(?<!\w)(?:{pattern})(?![\w+#])", flags)


_STRICT = {name: _compile(p, 0 if name in CASE_SENSITIVE else re.I) for name, p in SKILLS.items()}
_LOOSE = {name: _compile(p, re.I) for name, p in SKILLS.items()}
_NAMES = {name.casefold(): name for name in SKILLS}


@dataclass(frozen=True)
class Mention:
    skill: str
    start: int
    end: int


def find_mentions(text):
    """Every skill mention in running text, in order."""
    mentions = [Mention(name, *m.span()) for name, regex in _STRICT.items() for m in regex.finditer(text)]
    return sorted(mentions, key=lambda m: (m.start, m.end))


def skills_in_text(text):
    return {mention.skill for mention in find_mentions(text)}


def canonical_skills(item):
    """Known skills named by one entry of a skill list, such as "Java 17" or "ReactJS"."""
    exact = _NAMES.get(item.strip().casefold())
    return {exact} if exact else {name for name, regex in _LOOSE.items() if regex.search(item)}


def is_specific_term(item):
    """Whether an unknown skill is distinctive enough to look for in job text.

    A single ordinary word such as "Design" would match almost every job.
    """
    item = item.strip()
    return 2 < len(item) <= 40 and (" " in item or not item.isalpha() or not item[1:].islower())


def expand(skills):
    result = set(skills)
    for skill in skills:
        result.update(IMPLIES.get(skill, ()))
    return result
