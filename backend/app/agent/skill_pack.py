from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.agent.domain_skill import CollisionWarningSkill
from app.config import settings


DEFAULT_SKILL_PACK_DIR = Path(__file__).resolve().parent / "skill_packs" / "collision_warning"


@dataclass(frozen=True)
class AgentSkillPack:
    root: Path
    metadata: dict[str, str]
    skill_instructions: str
    domain_skill: CollisionWarningSkill
    tool_contracts: dict[str, dict[str, Any]]
    recovery_policy: dict[str, Any]
    examples: list[dict[str, Any]]

    def summary(self) -> dict[str, Any]:
        return {
            "pack_id": self.metadata.get("name", self.root.name),
            "description": self.metadata.get("description", ""),
            "version": self.domain_skill.version,
            "skill_profile": self.domain_skill.summary(),
            "tool_contracts": sorted(self.tool_contracts),
            "recovery_policies": sorted(self.recovery_policy),
            "examples": [str(example.get("case_id") or example.get("title") or index) for index, example in enumerate(self.examples, 1)],
        }


def load_collision_warning_skill_pack(pack_path: str | Path | None = None) -> AgentSkillPack:
    root = Path(pack_path or settings.AGENT_SKILL_PACK_PATH or DEFAULT_SKILL_PACK_DIR)
    skill_path = root / "SKILL.md"
    profile_path = root / "profile.json"
    if not skill_path.exists():
        raise FileNotFoundError(f"Skill Pack missing SKILL.md: {skill_path}")
    if not profile_path.exists():
        raise FileNotFoundError(f"Skill Pack missing profile.json: {profile_path}")

    skill_text = skill_path.read_text(encoding="utf-8")
    metadata, instructions = _parse_skill_markdown(skill_text)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    return AgentSkillPack(
        root=root,
        metadata=metadata,
        skill_instructions=instructions,
        domain_skill=CollisionWarningSkill(profile),
        tool_contracts=_load_named_json(root / "tool_contracts", "tool_id"),
        recovery_policy=_load_json(root / "recovery_policy.json"),
        examples=list(_load_named_json(root / "examples", "case_id").values()),
    )


def _parse_skill_markdown(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text.strip()
    _, frontmatter, body = text.split("---", 2)
    metadata: dict[str, str] = {}
    for line in frontmatter.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip('"')
    return metadata, body.strip()


def _load_named_json(directory: Path, id_key: str) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    if not directory.exists():
        return items
    for path in sorted(directory.glob("*.json")):
        data = _load_json(path)
        item_id = str(data.get(id_key) or path.stem)
        items[item_id] = data
    return items


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
