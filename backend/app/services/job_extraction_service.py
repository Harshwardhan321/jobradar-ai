"""Deterministic Job Requirement Extraction Engine (Stage 4.1).

Converts unstructured job titles and descriptions into structured requirements
without using LLMs or external NLP frameworks.
"""

from datetime import datetime, timezone
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.schemas.extraction import (
    BatchExtractionRequest,
    BatchExtractionResponse,
    JobCategory,
    JobExtractionResponse,
    JobRequirementsData,
    SeniorityLevel,
)
from app.services.profile_job_matching_service import mark_job_matches_stale
from app.services.skill_normalization_service import normalize_skill_list

EXTRACTION_VERSION = "1.0.0"
MAX_RESPONSIBILITIES = 10

# ---------------------------------------------------------------------------
# Section detection
# ---------------------------------------------------------------------------

_RESPONSIBILITY_HEADINGS = (
    "responsibilities",
    "key responsibilities",
    "role responsibilities",
    "what you'll do",
    "what you will do",
    "duties",
    "your impact",
    "in this role you will",
)

_REQUIRED_HEADINGS = (
    "requirements",
    "minimum qualifications",
    "basic qualifications",
    "required qualifications",
    "qualifications",
    "what you bring",
    "must have",
    "who you are",
)

_PREFERRED_HEADINGS = (
    "preferred qualifications",
    "preferred",
    "nice to have",
    "nice-to-have",
    "bonus",
    "bonus points",
    "desired",
    "plus",
)


def _classify_heading(line: str) -> Optional[str]:
    cleaned = re.sub(r"[:#*_\-]+$", "", line.strip().lower()).strip()
    if len(cleaned) > 60 or not cleaned:
        return None
    if any(cleaned == h or cleaned.startswith(f"{h} ") for h in _PREFERRED_HEADINGS):
        return "preferred"
    if any(cleaned == h or cleaned.startswith(f"{h} ") for h in _REQUIRED_HEADINGS):
        return "required"
    if any(cleaned == h or cleaned.startswith(f"{h} ") for h in _RESPONSIBILITY_HEADINGS):
        return "responsibilities"
    # Unrelated section heading (e.g. Benefits, Perks, About Us)
    if line.strip().endswith(":") and len(cleaned.split()) <= 5:
        return "general"
    return None


def _split_sections(description: str) -> list[tuple[str, str]]:
    """Return list of (section_kind, line_text) pairs."""
    tagged_lines: list[tuple[str, str]] = []
    current_section = "general"
    for raw_line in description.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading_kind = _classify_heading(line)
        if heading_kind is not None:
            current_section = heading_kind
            continue
        tagged_lines.append((current_section, line))
    return tagged_lines


# ---------------------------------------------------------------------------
# Category & Seniority Rules
# ---------------------------------------------------------------------------

_CATEGORY_RULES: list[tuple[JobCategory, list[re.Pattern[str]]]] = [
    (
        "engineering_management",
        [
            re.compile(r"\b(engineering manager|vp of engineering|head of engineering|director of engineering)\b", re.I),
        ],
    ),
    (
        "full_stack",
        [
            re.compile(r"\b(full[\s\-]?stack)\b", re.I),
        ],
    ),
    (
        "machine_learning",
        [
            re.compile(r"\b(machine learning|ml engineer|ai engineer|deep learning|nlp engineer|llm)\b", re.I),
        ],
    ),
    (
        "data_science",
        [
            re.compile(r"\b(data scientist|data science)\b", re.I),
        ],
    ),
    (
        "data_engineering",
        [
            re.compile(r"\b(data engineer|data engineering|analytics engineer|etl developer)\b", re.I),
        ],
    ),
    (
        "devops",
        [
            re.compile(r"\b(devops|site reliability|sre|platform engineer|infrastructure engineer)\b", re.I),
        ],
    ),
    (
        "cloud",
        [
            re.compile(r"\b(cloud engineer|cloud architect)\b", re.I),
        ],
    ),
    (
        "mobile",
        [
            re.compile(r"\b(mobile engineer|ios engineer|ios developer|android engineer|android developer|react native|flutter)\b", re.I),
        ],
    ),
    (
        "security",
        [
            re.compile(r"\b(security engineer|appsec|infosec|cybersecurity|application security)\b", re.I),
        ],
    ),
    (
        "qa_testing",
        [
            re.compile(r"\b(qa engineer|quality assurance|sdet|test automation|software engineer in test)\b", re.I),
        ],
    ),
    (
        "embedded",
        [
            re.compile(r"\b(embedded|firmware engineer)\b", re.I),
        ],
    ),
    (
        "frontend",
        [
            re.compile(r"\b(front[\s\-]?end|ui engineer)\b", re.I),
        ],
    ),
    (
        "backend",
        [
            re.compile(r"\b(back[\s\-]?end|api engineer)\b", re.I),
        ],
    ),
]


def extract_job_category(
    title: str, description: str
) -> tuple[JobCategory, str]:
    """Classify job category conservatively, preferring title signals."""
    title_matches: list[JobCategory] = []
    for category, patterns in _CATEGORY_RULES:
        if any(p.search(title) for p in patterns):
            title_matches.append(category)

    if len(title_matches) == 1:
        return title_matches[0], "high"
    if len(title_matches) > 1:
        # Prefer full_stack if both frontend and backend appear in title
        if "full_stack" in title_matches:
            return "full_stack", "high"
        if "frontend" in title_matches and "backend" in title_matches:
            return "full_stack", "medium"
        return title_matches[0], "medium"

    if description:
        desc_scores: dict[JobCategory, int] = {}
        for category, patterns in _CATEGORY_RULES:
            hits = sum(len(p.findall(description)) for p in patterns)
            if hits > 0:
                desc_scores[category] = hits
        if desc_scores:
            best_cat, best_hits = max(desc_scores.items(), key=lambda kv: kv[1])
            if best_hits >= 2:
                return best_cat, "medium"
            return best_cat, "low"

    return "unknown", "low"


_SENIORITY_TITLE_RULES: list[tuple[SeniorityLevel, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(intern|internship|co-op)\b", re.I)),
    ("entry_level", re.compile(r"\b(entry[\s\-]?level|new grad|graduate)\b", re.I)),
    ("junior", re.compile(r"\b(junior|jr\.?)\b", re.I)),
    ("mid_level", re.compile(r"\b(mid[\s\-]?level|intermediate)\b", re.I)),
    ("senior", re.compile(r"\b(senior|sr\.?)\b", re.I)),
    ("principal", re.compile(r"\b(principal|staff|distinguished)\b", re.I)),
    ("lead", re.compile(r"\b(tech lead|team lead|lead)\b", re.I)),
    ("director", re.compile(r"\b(director)\b", re.I)),
    ("manager", re.compile(r"\b(manager)\b", re.I)),
]


def extract_seniority(title: str, description: str) -> SeniorityLevel:
    """Extract seniority conservatively from title first, then unambiguous description."""
    title_hits: list[SeniorityLevel] = [
        level for level, pattern in _SENIORITY_TITLE_RULES if pattern.search(title)
    ]
    if len(title_hits) == 1:
        return title_hits[0]
    if len(title_hits) > 1:
        # e.g. "Senior Engineering Manager" -> manager; "Staff / Principal" -> principal
        if "director" in title_hits:
            return "director"
        if "manager" in title_hits:
            return "manager"
        if "principal" in title_hits:
            return "principal"
        if "junior" in title_hits and "senior" in title_hits:
            return "unknown"
        return title_hits[0]

    # Conservative description check (only explicit phrases, never bare 'lead')
    if description:
        if re.search(r"\b(junior|entry[\s\-]?level)\s+(engineer|developer|role)\b", description, re.I):
            return "junior"
        if re.search(r"\b(senior|sr\.?)\s+(engineer|developer|role)\b", description, re.I):
            return "senior"

    return "unknown"


# ---------------------------------------------------------------------------
# Experience Years Extraction
# ---------------------------------------------------------------------------

_EXP_RANGE_RE = re.compile(
    r"\b(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\+?\s*years?(?:\s+of)?(?:\s+[a-zA-Z/+]+){0,3}\s*(?:experience|exp)\b",
    re.I,
)
_EXP_RANGE_SIMPLE_RE = re.compile(
    r"\b(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*years?\b",
    re.I,
)
_EXP_MIN_RE = re.compile(
    r"(?:(?:at least|minimum(?: of)?|min\.?)\s*(\d{1,2})\+?\s*years?|\b(\d{1,2})\+\s*years?(?:\s+of)?(?:\s+[a-zA-Z/+]+){0,3}\s*(?:experience|exp)?)",
    re.I,
)
_EXP_EXACT_RE = re.compile(
    r"\b(\d{1,2})\s*years?\s+of\s+(?:[a-zA-Z/+]+\s+){0,2}experience\b",
    re.I,
)


def extract_experience_years(
    description: str,
) -> tuple[Optional[int], Optional[int]]:
    """Extract min/max years of experience while ignoring unrelated numbers."""
    if not description:
        return None, None

    # Ignore 401(k), dates, etc. by bounding realistic experience to 0..25 years
    for pattern in (_EXP_RANGE_RE, _EXP_RANGE_SIMPLE_RE):
        match = pattern.search(description)
        if match:
            low, high = int(match.group(1)), int(match.group(2))
            if 0 <= low <= high <= 25:
                return low, high

    min_match = _EXP_MIN_RE.search(description)
    if min_match:
        val = int(min_match.group(1) or min_match.group(2))
        if 0 <= val <= 25:
            return val, None

    exact_match = _EXP_EXACT_RE.search(description)
    if exact_match:
        val = int(exact_match.group(1))
        if 0 <= val <= 25:
            return val, None

    return None, None


# ---------------------------------------------------------------------------
# Curated Extensible Skills Taxonomy
# ---------------------------------------------------------------------------

SKILL_TAXONOMY: dict[str, list[re.Pattern[str]]] = {
    # Programming languages
    "Java": [re.compile(r"\bJava\b", re.I)],
    "Python": [re.compile(r"\bPython\b", re.I)],
    "JavaScript": [re.compile(r"\b(?:JavaScript|JS)\b", re.I)],
    "TypeScript": [re.compile(r"\b(?:TypeScript|TS)\b", re.I)],
    "C": [re.compile(r"(?<![A-Za-z0-9_+#\-])C(?![A-Za-z0-9_+#.\-])")],
    "C++": [re.compile(r"(?<![A-Za-z0-9_])C\+\+(?![A-Za-z0-9_])", re.I)],
    "C#": [re.compile(r"(?<![A-Za-z0-9_])C#(?![A-Za-z0-9_])", re.I)],
    "Go": [re.compile(r"\b(?:Go|Golang)\b")],
    "Rust": [re.compile(r"\bRust\b", re.I)],
    "Kotlin": [re.compile(r"\bKotlin\b", re.I)],
    "Swift": [re.compile(r"\bSwift\b", re.I)],
    "PHP": [re.compile(r"\bPHP\b", re.I)],
    "Ruby": [re.compile(r"\bRuby\b", re.I)],
    "SQL": [re.compile(r"\bSQL\b", re.I)],
    # Backend
    "Spring": [re.compile(r"\bSpring(?:\s+Framework)?\b", re.I)],
    "Spring Boot": [re.compile(r"\bSpring[\s\-]?Boot\b", re.I)],
    "Spring MVC": [re.compile(r"\bSpring\s+MVC\b", re.I)],
    "Hibernate": [re.compile(r"\bHibernate\b", re.I)],
    "JPA": [re.compile(r"\bJPA\b")],
    "Node.js": [re.compile(r"\bNode\.?js\b", re.I)],
    "Express": [re.compile(r"\bExpress(?:\.js)?\b")],
    "Django": [re.compile(r"\bDjango\b", re.I)],
    "Flask": [re.compile(r"\bFlask\b", re.I)],
    "FastAPI": [re.compile(r"\bFastAPI\b", re.I)],
    "REST APIs": [re.compile(r"\bREST(?:ful)?\s+APIs?\b", re.I)],
    "GraphQL": [re.compile(r"\bGraphQL\b", re.I)],
    "Microservices": [re.compile(r"\bMicroservices?\b", re.I)],
    # Frontend & Mobile
    "React Native": [re.compile(r"\bReact\s+Native\b", re.I)],
    "React": [re.compile(r"\bReact(?:\.js|JS)?\b(?!\s+Native)", re.I)],
    "Angular": [re.compile(r"\bAngular(?:JS)?\b", re.I)],
    "Vue": [re.compile(r"\bVue(?:\.js)?\b", re.I)],
    "HTML": [re.compile(r"\bHTML5?\b", re.I)],
    "CSS": [re.compile(r"\bCSS3?\b", re.I)],
    "Tailwind CSS": [re.compile(r"\bTailwind(?:\s+CSS)?\b", re.I)],
    # Databases
    "PostgreSQL": [re.compile(r"\b(?:PostgreSQL|Postgres)\b", re.I)],
    "MySQL": [re.compile(r"\bMySQL\b", re.I)],
    "MongoDB": [re.compile(r"\bMongoDB\b", re.I)],
    "Redis": [re.compile(r"\bRedis\b", re.I)],
    "SQL Server": [re.compile(r"\b(?:Microsoft\s+)?SQL\s+Server\b", re.I)],
    "Oracle": [re.compile(r"\bOracle(?:\s+DB)?\b", re.I)],
    # Cloud & DevOps
    "AWS": [re.compile(r"\b(?:AWS|Amazon\s+Web\s+Services)\b", re.I)],
    "Azure": [re.compile(r"\b(?:Microsoft\s+)?Azure\b", re.I)],
    "Google Cloud": [re.compile(r"\b(?:Google\s+Cloud|GCP)\b", re.I)],
    "Docker": [re.compile(r"\bDocker\b", re.I)],
    "Kubernetes": [re.compile(r"\b(?:Kubernetes|K8s)\b", re.I)],
    "Terraform": [re.compile(r"\bTerraform\b", re.I)],
    "Jenkins": [re.compile(r"\bJenkins\b", re.I)],
    "GitHub Actions": [re.compile(r"\bGitHub\s+Actions\b", re.I)],
    "CI/CD": [re.compile(r"\bCI\s*/\s*CD\b", re.I)],
    # Data & AI
    "Apache Spark": [re.compile(r"\b(?:Apache\s+)?Spark\b", re.I)],
    "Kafka": [re.compile(r"\b(?:Apache\s+)?Kafka\b", re.I)],
    "Pandas": [re.compile(r"\bPandas\b", re.I)],
    "NumPy": [re.compile(r"\bNumPy\b", re.I)],
    "TensorFlow": [re.compile(r"\bTensorFlow\b", re.I)],
    "PyTorch": [re.compile(r"\bPyTorch\b", re.I)],
    "scikit-learn": [re.compile(r"\bscikit[\s\-]?learn\b", re.I)],
    "Machine Learning": [re.compile(r"\bMachine\s+Learning\b", re.I)],
    "Generative AI": [re.compile(r"\bGenerative\s+AI\b", re.I)],
    # Tools
    "Git": [re.compile(r"\bGit\b", re.I)],
    "GitHub": [re.compile(r"\bGitHub\b", re.I)],
    "Linux": [re.compile(r"\bLinux\b", re.I)],
    "Jira": [re.compile(r"\bJira\b", re.I)],
}

_REQUIRED_LINE_RE = re.compile(
    r"\b(must have|required|requirement|proficient in|strong experience with|minimum)\b",
    re.I,
)
_PREFERRED_LINE_RE = re.compile(
    r"\b(preferred|nice to have|nice-to-have|bonus|plus|familiarity with|exposure to)\b",
    re.I,
)


def extract_skills(
    title: str, tagged_lines: list[tuple[str, str]]
) -> tuple[list[str], list[str], list[str]]:
    """Extract required, preferred, and context-free mentioned skills."""
    required: list[str] = []
    preferred: list[str] = []
    mentioned: list[str] = []

    def _add_unique(target: list[str], skill: str) -> None:
        if skill not in target:
            target.append(skill)

    # Check title mentions first (classified as mentioned unless in required context)
    for skill_name, patterns in SKILL_TAXONOMY.items():
        if any(p.search(title) for p in patterns):
            _add_unique(mentioned, skill_name)

    for section, line in tagged_lines:
        line_bucket = section
        if _PREFERRED_LINE_RE.search(line):
            line_bucket = "preferred"
        elif _REQUIRED_LINE_RE.search(line):
            line_bucket = "required"

        for skill_name, patterns in SKILL_TAXONOMY.items():
            if any(p.search(line) for p in patterns):
                if line_bucket == "required":
                    _add_unique(required, skill_name)
                elif line_bucket == "preferred":
                    _add_unique(preferred, skill_name)
                else:
                    _add_unique(mentioned, skill_name)

    # Ensure no skill appears in multiple buckets (required > preferred > mentioned)
    preferred = [s for s in preferred if s not in required]
    mentioned = [s for s in mentioned if s not in required and s not in preferred]
    return required, preferred, mentioned


# ---------------------------------------------------------------------------
# Responsibilities, Education & Certifications
# ---------------------------------------------------------------------------

def extract_responsibilities(tagged_lines: list[tuple[str, str]]) -> list[str]:
    """Extract up to MAX_RESPONSIBILITIES items from explicit responsibility sections."""
    items: list[str] = []
    for section, line in tagged_lines:
        if section != "responsibilities":
            continue
        cleaned = re.sub(r"^[\-\*\u2022\d.)]+\s*", "", line).strip()
        if len(cleaned) >= 10 and cleaned not in items:
            items.append(cleaned)
        if len(items) >= MAX_RESPONSIBILITIES:
            break
    return items


_EDUCATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Bachelor's degree", re.compile(r"\b(bachelor'?s(?:\s+degree)?|b\.?s\.?|b\.?a\.?|b\.?tech|b\.?e\.?)\b", re.I)),
    ("Master's degree", re.compile(r"\b(master'?s(?:\s+degree)?|m\.?s\.?|m\.?tech|m\.?sc\.?)\b", re.I)),
    ("Ph.D.", re.compile(r"\b(ph\.?d\.?|doctorate)\b", re.I)),
    ("Computer Science", re.compile(r"\bcomputer\s+science\b", re.I)),
    ("Software Engineering", re.compile(r"\bsoftware\s+engineering\b", re.I)),
    ("Mathematics / Statistics", re.compile(r"\b(mathematics|statistics)\b", re.I)),
]

_CERTIFICATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS Certified Solutions Architect", re.compile(r"\bAWS\s+Certified\s+Solutions\s+Architect\b", re.I)),
    ("AWS Certified Developer", re.compile(r"\bAWS\s+Certified\s+Developer\b", re.I)),
    ("Certified Kubernetes Administrator (CKA)", re.compile(r"\b(Certified\s+Kubernetes\s+Administrator|CKA)\b", re.I)),
    ("Certified Kubernetes Application Developer (CKAD)", re.compile(r"\b(Certified\s+Kubernetes\s+Application\s+Developer|CKAD)\b", re.I)),
    ("Google Cloud Certified", re.compile(r"\bGoogle\s+Cloud\s+Certified\b", re.I)),
    ("Microsoft Certified: Azure", re.compile(r"\bMicrosoft\s+Certified[:\s]+Azure\b", re.I)),
    ("CISSP", re.compile(r"\bCISSP\b")),
    ("PMP", re.compile(r"\bPMP\b")),
]


def extract_education_and_certifications(
    description: str,
) -> tuple[list[str], list[str]]:
    if not description:
        return [], []
    education = [
        label for label, pat in _EDUCATION_PATTERNS if pat.search(description)
    ]
    certs = [
        label for label, pat in _CERTIFICATION_PATTERNS if pat.search(description)
    ]
    return education, certs


# ---------------------------------------------------------------------------
# Orchestration & Persistence
# ---------------------------------------------------------------------------

def extract_job_requirements(
    title: str, description: Optional[str]
) -> JobRequirementsData:
    """Run deterministic requirement extraction on a job title and description."""
    clean_title = (title or "").strip()
    clean_desc = (description or "").strip()

    category, confidence = extract_job_category(clean_title, clean_desc)
    seniority = extract_seniority(clean_title, clean_desc)
    exp_min, exp_max = extract_experience_years(clean_desc)

    tagged_lines = _split_sections(clean_desc) if clean_desc else []
    required_skills, preferred_skills, mentioned_skills = extract_skills(
        clean_title, tagged_lines
    )
    responsibilities = extract_responsibilities(tagged_lines)
    education, certifications = extract_education_and_certifications(clean_desc)

    return JobRequirementsData(
        job_category=category,
        category_confidence=confidence,  # type: ignore[arg-type]
        seniority=seniority,
        experience_min_years=exp_min,
        experience_max_years=exp_max,
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        mentioned_skills=mentioned_skills,
        responsibilities=responsibilities,
        education_requirements=education,
        certifications=certifications,
    )


def _to_extraction_response(job: Job) -> JobExtractionResponse:
    reqs = (
        JobRequirementsData.model_validate(job.extracted_requirements)
        if job.extracted_requirements is not None
        else None
    )
    return JobExtractionResponse(
        job_id=job.id,
        extraction_status=job.extraction_status,  # type: ignore[arg-type]
        extraction_version=job.extraction_version,
        extracted_at=job.extracted_at,
        requirements=reqs,
    )


def _normalize_extracted_skills(
    db: Session, requirements: JobRequirementsData
) -> JobRequirementsData:
    """Normalize extracted skill buckets via canonical taxonomy while preserving raw values."""
    raw_req = list(requirements.required_skills)
    raw_pref = list(requirements.preferred_skills)
    raw_ment = list(requirements.mentioned_skills)

    req_norm = normalize_skill_list(db, raw_req, create_if_unknown=False)
    pref_norm = normalize_skill_list(db, raw_pref, create_if_unknown=False)
    ment_norm = normalize_skill_list(db, raw_ment, create_if_unknown=False)

    norm_required = req_norm.canonical_skills + [
        s for s in req_norm.unresolved_skills if s not in req_norm.canonical_skills
    ]
    norm_preferred = [
        s
        for s in (
            pref_norm.canonical_skills
            + [u for u in pref_norm.unresolved_skills if u not in pref_norm.canonical_skills]
        )
        if s not in norm_required
    ]
    norm_mentioned = [
        s
        for s in (
            ment_norm.canonical_skills
            + [u for u in ment_norm.unresolved_skills if u not in ment_norm.canonical_skills]
        )
        if s not in norm_required and s not in norm_preferred
    ]

    return requirements.model_copy(
        update={
            "required_skills": norm_required,
            "preferred_skills": norm_preferred,
            "mentioned_skills": norm_mentioned,
            "raw_required_skills": raw_req,
            "raw_preferred_skills": raw_pref,
            "raw_mentioned_skills": raw_ment,
        }
    )


def extract_and_persist_job(db: Session, job: Job) -> JobExtractionResponse:
    """Extract requirements for a Job, normalize skills, and persist to PostgreSQL."""
    try:
        requirements = extract_job_requirements(job.title, job.description)
        requirements = _normalize_extracted_skills(db, requirements)
        job.extracted_requirements = requirements.model_dump()
        job.extraction_status = "completed"
        job.extraction_version = EXTRACTION_VERSION
        job.extracted_at = datetime.now(timezone.utc)
        mark_job_matches_stale(db, job.id)
        db.commit()
        db.refresh(job)
        return _to_extraction_response(job)
    except Exception:
        db.rollback()
        job.extraction_status = "failed"
        job.extraction_version = EXTRACTION_VERSION
        job.extracted_at = datetime.now(timezone.utc)
        mark_job_matches_stale(db, job.id)
        db.commit()
        db.refresh(job)
        raise


def get_job_extraction(job: Job) -> JobExtractionResponse:
    """Return persisted extraction state for a Job."""
    return _to_extraction_response(job)


def extract_batch_jobs(
    db: Session, request: BatchExtractionRequest
) -> BatchExtractionResponse:
    """Extract requirements for a bounded batch of jobs."""
    stmt = select(Job).order_by(Job.id.asc())
    if request.only_pending and not request.force:
        stmt = stmt.where(Job.extraction_status == "pending")
    stmt = stmt.limit(request.limit)

    jobs = list(db.scalars(stmt).all())
    processed = 0
    skipped = 0
    failed = 0
    results: list[JobExtractionResponse] = []

    for job in jobs:
        if (
            not request.force
            and job.extraction_status == "completed"
            and job.extraction_version == EXTRACTION_VERSION
        ):
            skipped += 1
            continue
        try:
            res = extract_and_persist_job(db, job)
            results.append(res)
            processed += 1
        except Exception:
            failed += 1
            results.append(_to_extraction_response(job))

    return BatchExtractionResponse(
        processed_count=processed,
        skipped_count=skipped,
        failed_count=failed,
        results=results,
    )
