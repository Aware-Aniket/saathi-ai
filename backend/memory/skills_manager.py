"""Self-learning SKILL.md manager for Saathi AI."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_DIR = Path(__file__).resolve().parent
SKILLS_DIR = MEMORY_DIR / "skills"
STARTER_SKILL_NAMES = {"refund_chaser", "bill_manager"}


def _slugify_skill_name(skill_name: str) -> str:
    """Normalize a skill name into a safe lowercase snake_case file stem."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", skill_name.strip().lower()).strip("_")
    if not slug:
        raise ValueError("skill_name must contain at least one alphanumeric character")
    return slug


def _extract_frontmatter_field(content: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)}:\s*(.+)$", content, flags=re.MULTILINE)
    return match.group(1).strip().strip('"').strip("'") if match else None


def create_or_update_skill(
    skill_name: str,
    trigger_pattern: str,
    steps_markdown: str,
    skills_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Create or update a SKILL.md workflow file in backend/memory/skills/.

    Args:
        skill_name: Human-readable or snake_case name of the skill.
        trigger_pattern: Natural-language description or regex/phrase when this skill applies.
        steps_markdown: Ordered markdown steps for executing the workflow.
        skills_dir: Optional directory override (primarily for testing).
    """
    target_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    slug = _slugify_skill_name(skill_name)
    skill_file = target_dir / f"{slug}.md"
    now = datetime.now(timezone.utc).isoformat()

    existed = skill_file.exists()
    created_at = now
    if existed:
        existing_content = skill_file.read_text(encoding="utf-8")
        created_at = _extract_frontmatter_field(existing_content, "created_at") or now

    clean_steps = steps_markdown.strip()
    clean_trigger = trigger_pattern.strip()

    document = (
        "---\n"
        f"name: {slug}\n"
        f'trigger_pattern: "{clean_trigger}"\n'
        f"created_at: {created_at}\n"
        f"updated_at: {now}\n"
        "---\n\n"
        f"# {slug.replace('_', ' ').title()}\n\n"
        "## Trigger Pattern\n"
        f"{clean_trigger}\n\n"
        "## Workflow Steps\n"
        f"{clean_steps}\n"
    )

    skill_file.write_text(document, encoding="utf-8")

    try:
        rel_path = str(skill_file.relative_to(MEMORY_DIR.parent.parent))
    except ValueError:
        rel_path = str(skill_file)

    return {
        "status": "updated" if existed else "created",
        "skill_name": slug,
        "trigger_pattern": clean_trigger,
        "path": rel_path,
        "file_path": str(skill_file),
        "content": document,
    }


def list_skills(skills_dir: Path | str | None = None) -> list[dict[str, Any]]:
    """Discover all markdown skill files under backend/memory/skills/."""
    target_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    if not target_dir.exists():
        return []

    skills: list[dict[str, Any]] = []
    for skill_file in sorted(target_dir.glob("*.md")):
        if skill_file.name.lower() == "readme.md":
            continue
        content = skill_file.read_text(encoding="utf-8")
        try:
            rel_path = str(skill_file.relative_to(MEMORY_DIR.parent.parent))
        except ValueError:
            rel_path = str(skill_file)
        name = _extract_frontmatter_field(content, "name") or skill_file.stem
        skills.append(
            {
                "name": name,
                "trigger_pattern": _extract_frontmatter_field(content, "trigger_pattern") or "",
                "created_at": _extract_frontmatter_field(content, "created_at") or "",
                "updated_at": _extract_frontmatter_field(content, "updated_at") or "",
                "is_starter": name in STARTER_SKILL_NAMES,
                "is_newly_learned": name not in STARTER_SKILL_NAMES,
                "path": rel_path,
                "content": content,
            }
        )
    return skills


def get_skill(skill_name: str, skills_dir: Path | str | None = None) -> dict[str, str] | None:
    """Fetch a single skill by name."""
    target_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    slug = _slugify_skill_name(skill_name)
    skill_file = target_dir / f"{slug}.md"
    if not skill_file.exists():
        return None
    content = skill_file.read_text(encoding="utf-8")
    return {
        "name": slug,
        "trigger_pattern": _extract_frontmatter_field(content, "trigger_pattern") or "",
        "path": str(skill_file),
        "content": content,
    }
