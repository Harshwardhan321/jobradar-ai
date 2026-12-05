"""Curated canonical skill taxonomy and idempotent seeding."""

from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import Skill, SkillAlias


def normalize_lookup_key(raw: str) -> str:
    """Normalize a skill or alias string for case-insensitive, whitespace-normalized lookup."""
    return " ".join(raw.strip().lower().split())


@dataclass(frozen=True)
class CanonicalSkillSeed:
    name: str
    category: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    description: Optional[str] = None


CANONICAL_SKILLS: tuple[CanonicalSkillSeed, ...] = (
    # Programming languages
    CanonicalSkillSeed("Java", "programming_language"),
    CanonicalSkillSeed("Python", "programming_language"),
    CanonicalSkillSeed("JavaScript", "programming_language", aliases=("JS", "ECMAScript")),
    CanonicalSkillSeed("TypeScript", "programming_language", aliases=("TS",)),
    CanonicalSkillSeed("C", "programming_language"),
    CanonicalSkillSeed("C++", "programming_language", aliases=("CPP",)),
    CanonicalSkillSeed("C#", "programming_language", aliases=("CSharp", "C-Sharp")),
    CanonicalSkillSeed("Go", "programming_language", aliases=("Golang",)),
    CanonicalSkillSeed("Rust", "programming_language"),
    CanonicalSkillSeed("Kotlin", "programming_language"),
    CanonicalSkillSeed("Swift", "programming_language"),
    CanonicalSkillSeed("PHP", "programming_language"),
    CanonicalSkillSeed("Ruby", "programming_language"),
    CanonicalSkillSeed("SQL", "programming_language"),
    # Backend
    CanonicalSkillSeed("Spring", "backend", aliases=("Spring Framework",)),
    CanonicalSkillSeed("Spring Boot", "backend", aliases=("Springboot", "Spring-Boot")),
    CanonicalSkillSeed("Spring MVC", "backend"),
    CanonicalSkillSeed("Hibernate", "backend"),
    CanonicalSkillSeed("JPA", "backend"),
    CanonicalSkillSeed("Node.js", "backend", aliases=("NodeJS", "Node JS", "Node")),
    CanonicalSkillSeed("Express", "backend", aliases=("Express.js", "ExpressJS")),
    CanonicalSkillSeed("Django", "backend"),
    CanonicalSkillSeed("Flask", "backend"),
    CanonicalSkillSeed("FastAPI", "backend"),
    CanonicalSkillSeed("REST APIs", "backend", aliases=("REST", "REST API", "RESTful API", "RESTful APIs")),
    CanonicalSkillSeed("GraphQL", "backend"),
    CanonicalSkillSeed("Microservices", "backend"),
    # Frontend
    CanonicalSkillSeed("React", "frontend", aliases=("React.js", "ReactJS")),
    CanonicalSkillSeed("Angular", "frontend", aliases=("AngularJS",)),
    CanonicalSkillSeed("Vue", "frontend", aliases=("Vue.js", "VueJS")),
    CanonicalSkillSeed("HTML", "frontend", aliases=("HTML5",)),
    CanonicalSkillSeed("CSS", "frontend", aliases=("CSS3",)),
    CanonicalSkillSeed("Tailwind CSS", "frontend", aliases=("Tailwind", "TailwindCSS")),
    # Mobile
    CanonicalSkillSeed("React Native", "mobile"),
    CanonicalSkillSeed("Flutter", "mobile"),
    # Databases
    CanonicalSkillSeed("PostgreSQL", "database", aliases=("Postgres",)),
    CanonicalSkillSeed("MySQL", "database"),
    CanonicalSkillSeed("MongoDB", "database", aliases=("Mongo",)),
    CanonicalSkillSeed("Redis", "database"),
    CanonicalSkillSeed("SQL Server", "database", aliases=("MSSQL", "Microsoft SQL Server")),
    CanonicalSkillSeed("Oracle", "database", aliases=("Oracle DB",)),
    # Cloud & DevOps
    CanonicalSkillSeed("AWS", "cloud", aliases=("Amazon Web Services",)),
    CanonicalSkillSeed("Azure", "cloud", aliases=("Microsoft Azure",)),
    CanonicalSkillSeed("Google Cloud", "cloud", aliases=("GCP", "Google Cloud Platform")),
    CanonicalSkillSeed("Docker", "devops"),
    CanonicalSkillSeed("Kubernetes", "devops", aliases=("K8s",)),
    CanonicalSkillSeed("Terraform", "devops"),
    CanonicalSkillSeed("Jenkins", "devops"),
    CanonicalSkillSeed("GitHub Actions", "devops"),
    CanonicalSkillSeed("CI/CD", "devops", aliases=("CICD", "CI CD")),
    # Data & AI
    CanonicalSkillSeed("Apache Spark", "data_engineering", aliases=("Spark", "PySpark")),
    CanonicalSkillSeed("Kafka", "data_engineering", aliases=("Apache Kafka",)),
    CanonicalSkillSeed("Pandas", "data_science"),
    CanonicalSkillSeed("NumPy", "data_science"),
    CanonicalSkillSeed("TensorFlow", "machine_learning"),
    CanonicalSkillSeed("PyTorch", "machine_learning"),
    CanonicalSkillSeed("scikit-learn", "machine_learning", aliases=("sklearn", "scikit learn")),
    CanonicalSkillSeed("Machine Learning", "machine_learning", aliases=("ML",)),
    CanonicalSkillSeed("Generative AI", "machine_learning", aliases=("GenAI",)),
    # Tools
    CanonicalSkillSeed("Git", "tools"),
    CanonicalSkillSeed("GitHub", "tools"),
    CanonicalSkillSeed("Linux", "tools"),
    CanonicalSkillSeed("Jira", "tools"),
)


def seed_skill_taxonomy(db: Session) -> dict[str, int]:
    """Idempotently seed canonical skills and aliases without overwriting existing data."""
    skills_created = 0
    aliases_created = 0

    for entry in CANONICAL_SKILLS:
        norm_key = normalize_lookup_key(entry.name)
        skill = db.scalars(
            select(Skill)
            .where(
                (Skill.normalized_key == norm_key)
                | (func.lower(Skill.name) == norm_key)
            )
            .limit(1)
        ).first()

        if skill is None:
            skill = Skill(
                name=entry.name,
                normalized_key=norm_key,
                category=entry.category,
                description=entry.description,
                is_active=True,
            )
            db.add(skill)
            db.flush()
            skills_created += 1
        elif skill.normalized_key is None:
            skill.normalized_key = norm_key

        for alias in entry.aliases:
            norm_alias = normalize_lookup_key(alias)
            if not norm_alias or norm_alias == norm_key:
                continue
            existing_alias = db.scalars(
                select(SkillAlias)
                .where(SkillAlias.normalized_alias == norm_alias)
                .limit(1)
            ).first()
            if existing_alias is None:
                db.add(
                    SkillAlias(
                        skill_id=skill.id,
                        alias=alias,
                        normalized_alias=norm_alias,
                    )
                )
                aliases_created += 1

    db.commit()
    return {
        "skills_created": skills_created,
        "aliases_created": aliases_created,
    }
