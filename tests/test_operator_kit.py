from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hermes_operator_kit.cli import main  # noqa: E402
from hermes_operator_kit.config import load_config  # noqa: E402
from hermes_operator_kit.skills import discover_skills  # noqa: E402


def test_init_and_dry_run(tmp_path: Path) -> None:
    root = tmp_path / "hermes"
    assert main(["init", "--root", str(root), "--business", "Test Co", "--site", "example.com"]) == 0
    assert (root / "config.toml").exists()
    assert (root / "inputs" / "sample-signals.json").exists()
    assert (root / "brain" / "events.db").exists()
    assert (root / "skills" / "daily-brief" / "SKILL.md").exists()
    assert len(discover_skills(load_config(root))) == 4
    assert main(["doctor", "--root", str(root)]) == 0
    assert main(["run-daily", "--root", str(root), "--dry-run"]) == 0
    assert not list((root / "outputs" / "reports").glob("*.json"))


def test_run_daily_stages_actions_and_dashboard(tmp_path: Path) -> None:
    root = tmp_path / "hermes"
    assert main(["init", "--root", str(root), "--business", "Test Co", "--site", "example.com"]) == 0
    assert main(["run-daily", "--root", str(root)]) == 0
    reports = list((root / "outputs" / "reports").glob("*.json"))
    assert reports
    payload = json.loads(reports[0].read_text(encoding="utf-8"))
    assert payload["signals"]
    assert payload["actions"]
    assert main(["dashboard", "--root", str(root)]) == 0
    assert (root / "dashboard" / "index.html").exists()
    assert main(["actions", "--root", str(root), "list"]) == 0
    assert main(["brain", "--root", str(root), "search", "Traffic"]) == 0
    assert main(["skills", "--root", str(root), "list"]) == 0
    assert main(["skills", "--root", str(root), "run", "daily-brief", "--context", "Summarize the run"]) == 0
    assert main(["learn", "--root", str(root)]) == 0
    assert main(["paperboy", "--root", str(root), "digest"]) == 0
    assert (root / "outputs" / "learnings").exists()
    assert (root / "outputs" / "paperboy").exists()
