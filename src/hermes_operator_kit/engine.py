from __future__ import annotations

import json
import subprocess
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .action_store import ActionStore
from .brain import BrainStore
from .config import OperatorConfig
from .models import ActionProposal, Signal, SourceResult
from .notify import send_discord


def run_daily(config: OperatorConfig, *, dry_run: bool = False) -> dict[str, Any]:
    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sources = collect_sources(config)
    signals = analyze_sources(sources, config.guardrails)
    actions = decide_actions(signals, config.guardrails)
    report_text = render_report(config, run_id, sources, signals, actions, dry_run=dry_run)
    payload = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "business": {"name": config.business_name, "primary_site": config.primary_site},
        "dry_run": dry_run,
        "sources": [source.to_dict() for source in sources],
        "signals": [signal.to_dict() for signal in signals],
        "actions": [action.to_dict() for action in actions],
        "guardrails": dict(config.guardrails),
    }

    staged: list[str] = []
    report_path = None
    json_path = None
    discord_sent = False

    if not dry_run:
        config.reports_dir.mkdir(parents=True, exist_ok=True)
        report_path = config.reports_dir / f"{run_id}.md"
        json_path = config.reports_dir / f"{run_id}.json"
        report_path.write_text(report_text, encoding="utf-8")
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")

        brain = BrainStore(config.brain_db_path)
        brain.add_event(
            source="hermes-operator-kit",
            type="operator/report",
            title=f"{config.business_name} operator report {run_id}",
            content=report_text,
            payload={"run_id": run_id, "report_path": str(report_path), "json_path": str(json_path)},
        )
        for signal in signals:
            brain.add_event(
                source=signal.source,
                type=f"signal/{signal.kind}",
                title=signal.title,
                content=signal.detail,
                payload=signal.to_dict(),
            )

        store = ActionStore(config.data_dir / "actions.db")
        for action in actions:
            action_id = store.stage(
                kind=action.kind,
                proposal=action.to_dict(),
                source_ref=action.source_ref,
                note=action.title,
            )
            staged.append(action_id)
            brain.add_event(
                source="hermes-operator-kit",
                type="action/proposed",
                title=action.title,
                content=action.detail,
                payload={"action_id": action_id, "proposal": action.to_dict()},
            )
        discord_sent = send_discord(discord_summary(config, signals, actions), env_name=config.discord_webhook_env)

    return {
        "run_id": run_id,
        "dry_run": dry_run,
        "report_path": str(report_path) if report_path else None,
        "json_path": str(json_path) if json_path else None,
        "staged_actions": staged,
        "discord_sent": discord_sent,
        "text": report_text,
        "payload": payload,
    }


def collect_sources(config: OperatorConfig) -> list[SourceResult]:
    results = []
    for source in config.sources:
        if not source.name:
            results.append(SourceResult(name="unnamed", ok=False, error="source name is empty"))
            continue
        if source.type == "json_file":
            results.append(_collect_json_file(config.root, source.name, source.path, required=source.required))
        elif source.type == "command":
            results.append(_collect_command(source.name, source.command, timeout_seconds=source.timeout_seconds, required=source.required))
        else:
            results.append(SourceResult(name=source.name, ok=False, error=f"unsupported source type: {source.type}"))
    if not config.sources:
        results.append(SourceResult(name="config", ok=False, error="no sources configured"))
    return results


def _collect_json_file(root: Path, name: str, path: str, *, required: bool) -> SourceResult:
    file_path = Path(path)
    if not file_path.is_absolute():
        file_path = root / file_path
    if not file_path.exists():
        severity = "required source missing" if required else "optional source missing"
        return SourceResult(name=name, ok=not required, error=f"{severity}: {file_path}")
    try:
        return SourceResult(name=name, ok=True, payload=json.loads(file_path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        return SourceResult(name=name, ok=False, error=f"invalid JSON in {file_path}: {exc}")


def _collect_command(name: str, command: str, *, timeout_seconds: int, required: bool) -> SourceResult:
    if not command:
        return SourceResult(name=name, ok=not required, error="command is empty")
    try:
        completed = subprocess.run(
            command,
            shell=True,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        return SourceResult(name=name, ok=False, error=f"command timed out after {timeout_seconds}s")
    if completed.returncode != 0:
        return SourceResult(name=name, ok=False, error=completed.stderr.strip() or f"command exited {completed.returncode}")
    try:
        return SourceResult(name=name, ok=True, payload=json.loads(completed.stdout))
    except json.JSONDecodeError as exc:
        return SourceResult(name=name, ok=False, error=f"command did not return JSON: {exc}")


def analyze_sources(sources: list[SourceResult], guardrails: dict[str, Any]) -> list[Signal]:
    signals: list[Signal] = []
    for source in sources:
        if not source.ok:
            signals.append(
                Signal(
                    source=source.name,
                    kind="source_error",
                    severity="high",
                    title=f"{source.name} source failed",
                    detail=source.error or "source failed without detail",
                    payload=source.to_dict(),
                )
            )
            continue
        payload = source.payload
        signals.extend(_payload_alerts(source.name, payload))
        signals.extend(_traffic_signals(source.name, payload, guardrails))
        signals.extend(_lead_signals(source.name, payload, guardrails))
        signals.extend(_opportunity_signals(source.name, payload))
    return signals


def _payload_alerts(source_name: str, payload: dict[str, Any]) -> list[Signal]:
    out = []
    for item in payload.get("alerts", []) if isinstance(payload.get("alerts"), list) else []:
        out.append(
            Signal(
                source=source_name,
                kind="alert",
                severity=str(item.get("severity", "medium")),
                title=str(item.get("title", "Source alert")),
                detail=str(item.get("detail", "")),
                payload=dict(item),
            )
        )
    return out


def _traffic_signals(source_name: str, payload: dict[str, Any], guardrails: dict[str, Any]) -> list[Signal]:
    value = _number_at(payload, "traffic_drop_pct", ("traffic", "drop_pct"))
    threshold = float(guardrails.get("traffic_drop_alert_pct", 25))
    if value is None or value < threshold:
        return []
    return [
        Signal(
            source=source_name,
            kind="traffic_drop",
            severity="high",
            title=f"Traffic down {value:.1f}%",
            detail=f"Traffic drop crossed the {threshold:.1f}% alert threshold.",
            payload={"traffic_drop_pct": value, "threshold": threshold},
        )
    ]


def _lead_signals(source_name: str, payload: dict[str, Any], guardrails: dict[str, Any]) -> list[Signal]:
    value = _number_at(payload, "lead_drop_pct", ("leads", "drop_pct"))
    threshold = float(guardrails.get("lead_drop_alert_pct", 25))
    if value is None or value < threshold:
        return []
    return [
        Signal(
            source=source_name,
            kind="lead_drop",
            severity="high",
            title=f"Leads down {value:.1f}%",
            detail=f"Lead drop crossed the {threshold:.1f}% alert threshold.",
            payload={"lead_drop_pct": value, "threshold": threshold},
        )
    ]


def _opportunity_signals(source_name: str, payload: dict[str, Any]) -> list[Signal]:
    opportunities = payload.get("opportunities")
    if not isinstance(opportunities, list):
        return []
    out = []
    for item in opportunities[:10]:
        if not isinstance(item, dict):
            continue
        query = str(item.get("query") or item.get("keyword") or "untitled opportunity")
        impressions = item.get("impressions", "?")
        position = item.get("position", "?")
        out.append(
            Signal(
                source=source_name,
                kind="content_opportunity",
                severity="medium",
                title=f"Content opportunity: {query}",
                detail=f"Search demand opportunity with impressions={impressions}, position={position}.",
                payload=dict(item),
            )
        )
    return out


def decide_actions(signals: list[Signal], guardrails: dict[str, Any]) -> list[ActionProposal]:
    actions: list[ActionProposal] = []
    max_auto = int(guardrails.get("max_auto_actions_per_day", 0))
    auto_used = 0
    for signal in signals:
        source_ref = {"source": signal.source, "kind": signal.kind, "title": signal.title}
        if signal.kind == "content_opportunity":
            mode = "auto" if auto_used < max_auto else "review"
            if mode == "auto":
                auto_used += 1
            actions.append(
                ActionProposal(
                    source=signal.source,
                    kind="content_brief",
                    mode=mode,
                    title=f"Draft content brief for {signal.payload.get('query') or signal.title}",
                    detail="Turn this demand signal into a content brief or backlog item.",
                    payload={"signal": signal.to_dict()},
                    source_ref=source_ref,
                )
            )
        elif signal.kind in {"traffic_drop", "lead_drop", "source_error", "alert"}:
            actions.append(
                ActionProposal(
                    source=signal.source,
                    kind="operator_review",
                    mode="review",
                    title=f"Review: {signal.title}",
                    detail=signal.detail,
                    payload={"signal": signal.to_dict()},
                    source_ref=source_ref,
                )
            )
    return actions


def render_report(
    config: OperatorConfig,
    run_id: str,
    sources: list[SourceResult],
    signals: list[Signal],
    actions: list[ActionProposal],
    *,
    dry_run: bool,
) -> str:
    ok_sources = sum(1 for source in sources if source.ok)
    lines = [
        f"# {config.business_name} Operator Report - {run_id}",
        "",
        f"- Primary site: {config.primary_site}",
        f"- Dry run: {str(dry_run).lower()}",
        f"- Sources OK: {ok_sources}/{len(sources)}",
        f"- Signals: {len(signals)}",
        f"- Proposed actions: {len(actions)}",
        "",
        "## Signals",
        "",
    ]
    if not signals:
        lines.append("No signals crossed thresholds.")
    for signal in signals:
        lines.append(f"- [{signal.severity}] {signal.title} ({signal.source})")
        if signal.detail:
            lines.append(f"  {signal.detail}")
    lines.extend(["", "## Proposed Actions", ""])
    if not actions:
        lines.append("No actions proposed.")
    for action in actions:
        lines.append(f"- [{action.mode}] {action.kind}: {action.title}")
        if action.detail:
            lines.append(f"  {action.detail}")
    lines.extend(["", "## Guardrails", "", "```json"])
    lines.append(json.dumps(config.guardrails, indent=2, ensure_ascii=True, sort_keys=True))
    lines.append("```")
    return "\n".join(lines).rstrip() + "\n"


def discord_summary(config: OperatorConfig, signals: list[Signal], actions: list[ActionProposal]) -> str:
    high = sum(1 for signal in signals if signal.severity.lower() == "high")
    return (
        f"{config.business_name} operator report: {len(signals)} signals "
        f"({high} high), {len(actions)} proposed actions. "
        "Run `hermes-kit actions --root <root> list` on the server to review."
    )


def _number_at(payload: dict[str, Any], flat_key: str, nested_key: tuple[str, str]) -> float | None:
    value = payload.get(flat_key)
    if value is None:
        parent = payload.get(nested_key[0])
        if isinstance(parent, dict):
            value = parent.get(nested_key[1])
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
