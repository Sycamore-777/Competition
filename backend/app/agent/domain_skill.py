from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings


DEFAULT_SKILL_PROFILE = Path(__file__).resolve().parent / "skill_packs" / "collision_warning" / "profile.json"
LEGACY_SKILL_PROFILE = Path(__file__).resolve().parent / "skills" / "collision_warning_v1.json"


@dataclass(frozen=True)
class RiskThresholds:
    high_probability: float
    warning_probability: float
    close_distance_m: float
    warning_distance_m: float
    physics_distance_ratio: float
    physics_tca_delta_seconds: float


class CollisionWarningSkill:
    def __init__(self, profile: dict[str, Any]):
        self.profile = profile
        thresholds = profile.get("risk_policy", {}).get("thresholds", {})
        self.risk_thresholds = RiskThresholds(
            high_probability=float(thresholds.get("high_probability", 1e-3)),
            warning_probability=float(thresholds.get("warning_probability", 1e-4)),
            close_distance_m=float(thresholds.get("close_distance_m", 500)),
            warning_distance_m=float(thresholds.get("warning_distance_m", 1000)),
            physics_distance_ratio=float(thresholds.get("physics_distance_ratio", 10)),
            physics_tca_delta_seconds=float(thresholds.get("physics_tca_delta_seconds", 300)),
        )

    @property
    def profile_id(self) -> str:
        return str(self.profile.get("profile_id", "collision-warning/cdm-v1"))

    @property
    def version(self) -> str:
        return str(self.profile.get("version", "1.0"))

    @property
    def name(self) -> str:
        return str(self.profile.get("name", "空间碰撞预警处置 Skill"))

    @property
    def required_cdm_keys(self) -> list[str]:
        return list(self.profile.get("fields", {}).get("required_cdm_keys") or [])

    @property
    def field_aliases(self) -> dict[str, str]:
        return dict(self.profile.get("fields", {}).get("aliases") or {})

    @property
    def risk_rules(self) -> dict[str, dict[str, Any]]:
        return dict(self.profile.get("risk_policy", {}).get("rules") or {})

    @property
    def harness_checks(self) -> list[dict[str, Any]]:
        return list(self.profile.get("validation_harness", {}).get("checks") or [])

    def rule(self, rule_id: str) -> dict[str, Any]:
        return dict(self.risk_rules.get(rule_id) or {})

    def summary(self) -> dict[str, str]:
        return {
            "profile_id": self.profile_id,
            "name": self.name,
            "version": self.version,
        }


def load_collision_warning_skill(profile_path: str | Path | None = None) -> CollisionWarningSkill:
    path = Path(profile_path or settings.AGENT_SKILL_PROFILE_PATH or DEFAULT_SKILL_PROFILE)
    if path.is_dir():
        path = path / "profile.json"
    if not path.exists() and path == DEFAULT_SKILL_PROFILE:
        path = LEGACY_SKILL_PROFILE
    data = json.loads(path.read_text(encoding="utf-8"))
    return CollisionWarningSkill(data)
