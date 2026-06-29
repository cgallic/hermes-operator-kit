from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .action_store import ActionStore
from .config import OperatorConfig


def render_dashboard(config: OperatorConfig) -> Path:
    config.dashboard_dir.mkdir(parents=True, exist_ok=True)
    latest_report = _latest_report(config.reports_dir)
    report_payload = _load_json(latest_report) if latest_report else {}
    actions = ActionStore(config.data_dir / "actions.db").list(include_terminal=False)
    html_text = _html(config, report_payload, actions)
    out = config.dashboard_dir / "index.html"
    out.write_text(html_text, encoding="utf-8")
    return out


def _latest_report(reports_dir: Path) -> Path | None:
    if not reports_dir.exists():
        return None
    reports = sorted(reports_dir.glob("*.json"), reverse=True)
    return reports[0] if reports else None


def _load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _html(config: OperatorConfig, payload: dict[str, Any], actions: list[dict[str, Any]]) -> str:
    signals = payload.get("signals", [])
    report_id = payload.get("run_id", "no report yet")
    cards = "\n".join(_signal_card(signal) for signal in signals) or "<p>No signals yet.</p>"
    action_rows = "\n".join(_action_row(action) for action in actions) or "<tr><td colspan=\"4\">No open actions.</td></tr>"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(config.business_name)} Operator Dashboard</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 0; color: #151515; background: #f6f7f8; }}
    main {{ max-width: 1040px; margin: 0 auto; padding: 32px 20px; }}
    h1 {{ font-size: 28px; margin: 0 0 6px; }}
    h2 {{ font-size: 18px; margin-top: 28px; }}
    .muted {{ color: #62676d; }}
    .grid {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }}
    .card {{ background: white; border: 1px solid #dde1e5; border-radius: 8px; padding: 14px; }}
    .severity {{ text-transform: uppercase; font-size: 12px; letter-spacing: .04em; color: #6a3a00; }}
    table {{ width: 100%; border-collapse: collapse; background: white; border: 1px solid #dde1e5; }}
    th, td {{ text-align: left; border-bottom: 1px solid #e7eaee; padding: 10px; vertical-align: top; }}
    th {{ font-size: 12px; text-transform: uppercase; color: #62676d; }}
    code {{ background: #eceff3; padding: 2px 5px; border-radius: 4px; }}
  </style>
</head>
<body>
  <main>
    <h1>{html.escape(config.business_name)} Operator Dashboard</h1>
    <div class="muted">Report: {html.escape(str(report_id))} | Site: {html.escape(config.primary_site)}</div>

    <h2>Signals</h2>
    <section class="grid">{cards}</section>

    <h2>Open Actions</h2>
    <table>
      <thead><tr><th>ID</th><th>State</th><th>Kind</th><th>Proposal</th></tr></thead>
      <tbody>{action_rows}</tbody>
    </table>
  </main>
</body>
</html>
"""


def _signal_card(signal: dict[str, Any]) -> str:
    return (
        "<article class=\"card\">"
        f"<div class=\"severity\">{html.escape(str(signal.get('severity', '')))}</div>"
        f"<strong>{html.escape(str(signal.get('title', 'Untitled signal')))}</strong>"
        f"<p>{html.escape(str(signal.get('detail', '')))}</p>"
        f"<div class=\"muted\">{html.escape(str(signal.get('source', 'unknown source')))}</div>"
        "</article>"
    )


def _action_row(action: dict[str, Any]) -> str:
    proposal = action.get("proposal") or {}
    title = proposal.get("title") if isinstance(proposal, dict) else ""
    return (
        "<tr>"
        f"<td><code>{html.escape(str(action.get('id', '')))}</code></td>"
        f"<td>{html.escape(str(action.get('state', '')))}</td>"
        f"<td>{html.escape(str(action.get('kind', '')))}</td>"
        f"<td>{html.escape(str(title or ''))}</td>"
        "</tr>"
    )
