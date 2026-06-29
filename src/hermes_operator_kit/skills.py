from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .brain import BrainStore
from .config import OperatorConfig


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    body: str
    metadata: dict[str, str]


def discover_skills(config: OperatorConfig) -> list[Skill]:
    skills: list[Skill] = []
    seen: set[str] = set()
    for root_value in config.skill_roots:
        root = Path(root_value)
        if not root.is_absolute():
            root = config.root / root
        if not root.exists():
            continue
        candidates = list(root.glob("*/SKILL.md")) + list(root.glob("*/Skill.md"))
        for path in sorted(candidates):
            key = str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            skills.append(load_skill(path))
    return skills


def find_skill(config: OperatorConfig, name: str) -> Skill:
    wanted = _slug(name)
    for skill in discover_skills(config):
        if _slug(skill.name) == wanted or _slug(skill.path.parent.name) == wanted:
            return skill
    raise KeyError(name)


def load_skill(path: Path | str) -> Skill:
    skill_path = Path(path)
    text = skill_path.read_text(encoding="utf-8")
    metadata, body = _split_frontmatter(text)
    name = metadata.get("name") or skill_path.parent.name
    description = metadata.get("description") or ""
    return Skill(name=name, description=description, path=skill_path, body=body.strip(), metadata=metadata)


def render_skill_prompt(
    config: OperatorConfig,
    skill: Skill,
    *,
    context: str = "",
    brain_query: str = "",
    limit: int = 5,
) -> str:
    brain = BrainStore(config.brain_db_path)
    query = brain_query or context or skill.name
    memories = brain.search(query, limit=limit) if query else brain.list_events(limit=limit)
    memory_text = "\n".join(_format_memory(item) for item in memories) or "- No local Brain matches yet."
    return f"""# Skill Run: {skill.name}

Description: {skill.description}

## Operator Context

{context or "No extra context supplied."}

## Recent Brain Context

{memory_text}

## Skill Instructions

{skill.body}

## Output Contract

Return the smallest useful artifact for the operator. Keep external actions as
drafts or proposed actions unless the workspace has a reviewed executor.
"""


def run_skill(
    config: OperatorConfig,
    skill_name: str,
    *,
    context: str = "",
    brain_query: str = "",
    write: bool = True,
) -> dict[str, Any]:
    skill = find_skill(config, skill_name)
    prompt = render_skill_prompt(config, skill, context=context, brain_query=brain_query)
    output_path = None
    if write:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        out_dir = config.skill_outputs_dir / _slug(skill.name)
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = out_dir / f"{stamp}.md"
        output_path.write_text(prompt, encoding="utf-8")
        BrainStore(config.brain_db_path).add_event(
            source="hermes-operator-kit",
            type="skill/run",
            title=f"Skill run: {skill.name}",
            content=prompt,
            payload={"skill": skill.name, "path": str(output_path)},
        )
    return {"skill": skill.name, "path": str(output_path) if output_path else None, "prompt": prompt}


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    metadata: dict[str, str] = {}
    for raw in parts[1].splitlines():
        line = raw.strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")
    return metadata, parts[2]


def _format_memory(item: dict[str, Any]) -> str:
    payload = item.get("payload") or {}
    suffix = f" payload={json.dumps(payload, ensure_ascii=True, sort_keys=True)}" if payload else ""
    return f"- {item.get('ts')} [{item.get('source')}/{item.get('type')}] {item.get('title')}{suffix}"


def _slug(value: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in value).strip("-")
