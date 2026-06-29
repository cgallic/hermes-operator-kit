from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_GUARDRAILS = {
    "max_auto_actions_per_day": 0,
    "traffic_drop_alert_pct": 25,
    "lead_drop_alert_pct": 25,
    "ad_pause_roas_below": 1.0,
    "ad_scale_roas_above": 3.0,
    "auto_execute_ad_changes": False,
}


@dataclass
class SourceConfig:
    name: str
    type: str
    path: str = ""
    command: str = ""
    required: bool = False
    timeout_seconds: int = 30


@dataclass
class OperatorConfig:
    root: Path
    timezone: str = "UTC"
    report_hour_utc: int = 13
    skill_roots: list[str] = field(default_factory=lambda: ["skills"])
    business_name: str = "Example Co"
    primary_site: str = "example.com"
    discord_webhook_env: str = "DISCORD_WEBHOOK_URL"
    guardrails: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_GUARDRAILS))
    sources: list[SourceConfig] = field(default_factory=list)

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def inputs_dir(self) -> Path:
        return self.root / "inputs"

    @property
    def reports_dir(self) -> Path:
        return self.root / "outputs" / "reports"

    @property
    def dashboard_dir(self) -> Path:
        return self.root / "dashboard"

    @property
    def deploy_dir(self) -> Path:
        return self.root / "deploy"

    @property
    def brain_db_path(self) -> Path:
        return self.root / "brain" / "events.db"

    @property
    def skills_dir(self) -> Path:
        return self.root / "skills"

    @property
    def skill_outputs_dir(self) -> Path:
        return self.root / "outputs" / "skills"

    @property
    def env_path(self) -> Path:
        return self.root / ".env"


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def load_config(root: Path | str) -> OperatorConfig:
    root_path = Path(root).expanduser().resolve()
    config_path = root_path / "config.toml"
    if not config_path.exists():
        raise FileNotFoundError(f"missing config: {config_path}")

    load_env(root_path / ".env")
    raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    workspace = raw.get("workspace", {})
    business = raw.get("business", {})
    notifications = raw.get("notifications", {})
    guardrails = dict(DEFAULT_GUARDRAILS)
    guardrails.update(raw.get("guardrails", {}))

    sources = []
    for item in raw.get("sources", []):
        sources.append(
            SourceConfig(
                name=str(item.get("name", "")).strip(),
                type=str(item.get("type", "")).strip(),
                path=str(item.get("path", "")).strip(),
                command=str(item.get("command", "")).strip(),
                required=bool(item.get("required", False)),
                timeout_seconds=int(item.get("timeout_seconds", 30)),
            )
        )

    return OperatorConfig(
        root=root_path,
        timezone=str(workspace.get("timezone", "UTC")),
        report_hour_utc=int(workspace.get("report_hour_utc", 13)),
        skill_roots=[str(item) for item in workspace.get("skill_roots", ["skills"])],
        business_name=str(business.get("name", "Example Co")),
        primary_site=str(business.get("primary_site", "example.com")),
        discord_webhook_env=str(notifications.get("discord_webhook_env", "DISCORD_WEBHOOK_URL")),
        guardrails=guardrails,
        sources=sources,
    )


def default_config_text(business: str, site: str) -> str:
    return f"""[workspace]
timezone = "UTC"
report_hour_utc = 13
skill_roots = ["skills"]

[business]
name = "{_toml_escape(business)}"
primary_site = "{_toml_escape(site)}"

[notifications]
discord_webhook_env = "DISCORD_WEBHOOK_URL"

[guardrails]
max_auto_actions_per_day = 0
traffic_drop_alert_pct = 25
lead_drop_alert_pct = 25
ad_pause_roas_below = 1.0
ad_scale_roas_above = 3.0
auto_execute_ad_changes = false

[[sources]]
name = "sample"
type = "json_file"
path = "inputs/sample-signals.json"
required = false
timeout_seconds = 30

[brain]
db_path = "brain/events.db"
"""


def _toml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
