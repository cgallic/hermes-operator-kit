from __future__ import annotations

import argparse
import json
import shutil
import sys
from importlib import resources
from pathlib import Path

from .action_store import ActionStore
from .brain import BrainStore
from .config import default_config_text, load_config
from .dashboard import render_dashboard
from .engine import run_daily
from .loops import build_paperboy_digest, discord_smoke, ingest_rss, ingest_url, learn_patterns
from .skills import discover_skills, find_skill, run_skill


SAMPLE_SIGNALS = {
    "traffic_drop_pct": 31.5,
    "lead_drop_pct": 12.0,
    "mrr": 1200,
    "active_subscriptions": 12,
    "past_due_subscriptions": 1,
    "opportunities": [
        {
            "query": "after hours answering service",
            "page": "/blog/after-hours-answering",
            "impressions": 1400,
            "clicks": 28,
            "position": 8.4,
            "ctr": 0.02,
        }
    ],
    "alerts": [
        {
            "severity": "medium",
            "title": "Example integration warning",
            "detail": "Replace the sample source with your real analytics adapters.",
        }
    ],
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hermes-kit", description="Upgrade an existing Hermes install with operator loops.")
    sub = parser.add_subparsers(required=True)

    init = sub.add_parser("init", help="Create a workspace.")
    init.add_argument("--root", required=True)
    init.add_argument("--business", required=True)
    init.add_argument("--site", required=True)
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)

    doctor = sub.add_parser("doctor", help="Validate a workspace.")
    doctor.add_argument("--root", required=True)
    doctor.set_defaults(func=cmd_doctor)

    daily = sub.add_parser("run-daily", help="Collect sources, write report, and stage actions.")
    daily.add_argument("--root", required=True)
    daily.add_argument("--dry-run", action="store_true")
    daily.set_defaults(func=cmd_run_daily)

    dash = sub.add_parser("dashboard", help="Render static dashboard HTML.")
    dash.add_argument("--root", required=True)
    dash.set_defaults(func=cmd_dashboard)

    actions = sub.add_parser("actions", help="Inspect or update queued actions.")
    actions.add_argument("--root", required=True)
    action_sub = actions.add_subparsers(required=True)

    list_cmd = action_sub.add_parser("list", help="List actions.")
    list_cmd.add_argument("--state", default="")
    list_cmd.set_defaults(func=cmd_actions_list)

    show_cmd = action_sub.add_parser("show", help="Show one action.")
    show_cmd.add_argument("action_id")
    show_cmd.set_defaults(func=cmd_actions_show)

    approve_cmd = action_sub.add_parser("approve", help="Approve one action.")
    approve_cmd.add_argument("action_id")
    approve_cmd.add_argument("--who", default="operator")
    approve_cmd.set_defaults(func=cmd_actions_approve)

    reject_cmd = action_sub.add_parser("reject", help="Reject one action.")
    reject_cmd.add_argument("action_id")
    reject_cmd.add_argument("--who", default="operator")
    reject_cmd.add_argument("--note", default="rejected")
    reject_cmd.set_defaults(func=cmd_actions_reject)

    brain = sub.add_parser("brain", help="Inspect or update the local Brain event log.")
    brain.add_argument("--root", required=True)
    brain_sub = brain.add_subparsers(required=True)

    brain_add = brain_sub.add_parser("add", help="Add one Brain event.")
    brain_add.add_argument("--source", required=True)
    brain_add.add_argument("--type", required=True)
    brain_add.add_argument("--title", required=True)
    brain_add.add_argument("--content", default="")
    brain_add.add_argument("--payload-json", default="{}")
    brain_add.set_defaults(func=cmd_brain_add)

    brain_search = brain_sub.add_parser("search", help="Search Brain events.")
    brain_search.add_argument("query")
    brain_search.add_argument("--limit", type=int, default=10)
    brain_search.set_defaults(func=cmd_brain_search)

    brain_list = brain_sub.add_parser("list", help="List recent Brain events.")
    brain_list.add_argument("--limit", type=int, default=10)
    brain_list.set_defaults(func=cmd_brain_list)

    brain_ingest = brain_sub.add_parser("ingest-file", help="Ingest a text file into Brain.")
    brain_ingest.add_argument("path")
    brain_ingest.add_argument("--source", default="operator")
    brain_ingest.add_argument("--type", default="document")
    brain_ingest.set_defaults(func=cmd_brain_ingest_file)

    skills = sub.add_parser("skills", help="List, show, or render local skills.")
    skills.add_argument("--root", required=True)
    skills_sub = skills.add_subparsers(required=True)

    skills_list = skills_sub.add_parser("list", help="List skills.")
    skills_list.set_defaults(func=cmd_skills_list)

    skills_show = skills_sub.add_parser("show", help="Show a skill.")
    skills_show.add_argument("name")
    skills_show.set_defaults(func=cmd_skills_show)

    skills_run = skills_sub.add_parser("run", help="Render a skill prompt with Brain context.")
    skills_run.add_argument("name")
    skills_run.add_argument("--context", default="")
    skills_run.add_argument("--brain-query", default="")
    skills_run.add_argument("--print", action="store_true")
    skills_run.set_defaults(func=cmd_skills_run)

    learn = sub.add_parser("learn", help="Extract self-learning patterns from recent Brain events.")
    learn.add_argument("--root", required=True)
    learn.add_argument("--limit", type=int, default=200)
    learn.set_defaults(func=cmd_learn)

    research = sub.add_parser("research", help="Ingest research into Brain.")
    research.add_argument("--root", required=True)
    research_sub = research.add_subparsers(required=True)

    research_rss = research_sub.add_parser("rss", help="Ingest an RSS feed into Brain.")
    research_rss.add_argument("url")
    research_rss.add_argument("--source", default="research/rss")
    research_rss.add_argument("--limit", type=int, default=10)
    research_rss.set_defaults(func=cmd_research_rss)

    research_url = research_sub.add_parser("url", help="Ingest one URL into Brain.")
    research_url.add_argument("url")
    research_url.add_argument("--source", default="research/url")
    research_url.set_defaults(func=cmd_research_url)

    paperboy = sub.add_parser("paperboy", help="Build paperboy digests from Brain.")
    paperboy.add_argument("--root", required=True)
    paperboy_sub = paperboy.add_subparsers(required=True)

    paperboy_digest = paperboy_sub.add_parser("digest", help="Write a research/signal digest.")
    paperboy_digest.add_argument("--query", default="")
    paperboy_digest.add_argument("--limit", type=int, default=12)
    paperboy_digest.add_argument("--send-discord", action="store_true")
    paperboy_digest.set_defaults(func=cmd_paperboy_digest)

    discord = sub.add_parser("discord", help="Discord setup and smoke checks.")
    discord.add_argument("--root", required=True)
    discord_sub = discord.add_subparsers(required=True)

    discord_test = discord_sub.add_parser("test", help="Send one test notification.")
    discord_test.add_argument("--message", default="Hermes Operator Kit Discord smoke test.")
    discord_test.set_defaults(func=cmd_discord_test)

    return parser


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    if root.exists() and any(root.iterdir()) and not args.force:
        raise RuntimeError(f"{root} is not empty; pass --force to add operator kit files")

    for path in (
        root / "inputs",
        root / "data",
        root / "brain",
        root / "skills",
        root / "outputs" / "reports",
        root / "outputs" / "skills",
        root / "dashboard",
        root / "deploy",
    ):
        path.mkdir(parents=True, exist_ok=True)

    _write(root / "config.toml", default_config_text(args.business, args.site), overwrite=args.force)
    _write(root / ".env.example", "DISCORD_WEBHOOK_URL=\n", overwrite=args.force)
    _write(root / "inputs" / "sample-signals.json", json.dumps(SAMPLE_SIGNALS, indent=2) + "\n", overwrite=args.force)
    _write(root / "deploy" / "crontab.sample", _crontab(root), overwrite=args.force)
    _write(root / "deploy" / "hermes-kit-daily.service", _systemd_service(root), overwrite=args.force)
    _write(root / "deploy" / "hermes-kit-daily.timer", _systemd_timer(), overwrite=args.force)
    ActionStore(root / "data" / "actions.db")
    BrainStore(root / "brain" / "events.db").add_event(
        source="hermes-operator-kit",
        type="workspace/init",
        title="Workspace initialized",
        content=f"Initialized {args.business} at {root}",
        payload={"business": args.business, "site": args.site},
    )
    _copy_operator_skills(root / "skills", overwrite=args.force)
    print(f"initialized {root}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    checks = [
        ("config", config.root / "config.toml"),
        ("data", config.data_dir),
        ("brain", config.brain_db_path),
        ("skills", config.skills_dir),
        ("inputs", config.inputs_dir),
        ("reports", config.reports_dir),
        ("dashboard", config.dashboard_dir),
    ]
    failed = False
    for label, path in checks:
        ok = path.exists()
        print(f"{'ok' if ok else 'missing'} {label}: {path}")
        failed = failed or not ok
    if not config.sources:
        print("missing sources: config has no sources")
        failed = True
    else:
        print(f"ok sources: {len(config.sources)} configured")
    print(f"ok skills: {len(discover_skills(config))} discovered")
    env_name = config.discord_webhook_env
    print(f"info discord env: {env_name} ({'set' if env_name in __import__('os').environ else 'not set'})")
    return 1 if failed else 0


def cmd_run_daily(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    result = run_daily(config, dry_run=args.dry_run)
    if args.dry_run:
        print(result["text"])
    else:
        print(f"report: {result['report_path']}")
        print(f"json: {result['json_path']}")
        print(f"staged actions: {len(result['staged_actions'])}")
        print(f"discord sent: {result['discord_sent']}")
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    path = render_dashboard(config)
    print(f"dashboard: {path}")
    return 0


def cmd_actions_list(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    store = ActionStore(config.data_dir / "actions.db")
    actions = store.list(state=args.state or None)
    for action in actions:
        proposal = action.get("proposal") or {}
        title = proposal.get("title", "") if isinstance(proposal, dict) else ""
        print(f"{action['id']}\t{action['state']}\t{action['kind']}\t{title}")
    return 0


def cmd_actions_show(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    action = ActionStore(config.data_dir / "actions.db").get(args.action_id)
    if not action:
        raise KeyError(args.action_id)
    print(json.dumps(action, indent=2, ensure_ascii=True))
    return 0


def cmd_actions_approve(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    action = ActionStore(config.data_dir / "actions.db").set_state(args.action_id, "approved", who=args.who)
    print(f"approved {action['id']}")
    return 0


def cmd_actions_reject(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    action = ActionStore(config.data_dir / "actions.db").set_state(args.action_id, "rejected", who=args.who, note=args.note)
    print(f"rejected {action['id']}")
    return 0


def cmd_brain_add(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    try:
        payload = json.loads(args.payload_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid --payload-json: {exc}") from exc
    event_id = BrainStore(config.brain_db_path).add_event(
        source=args.source,
        type=args.type,
        title=args.title,
        content=args.content,
        payload=payload,
    )
    print(event_id)
    return 0


def cmd_brain_search(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    for event in BrainStore(config.brain_db_path).search(args.query, limit=args.limit):
        print(_event_line(event))
    return 0


def cmd_brain_list(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    for event in BrainStore(config.brain_db_path).list_events(limit=args.limit):
        print(_event_line(event))
    return 0


def cmd_brain_ingest_file(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    event_id = BrainStore(config.brain_db_path).ingest_file(args.path, source=args.source, type=args.type)
    print(event_id)
    return 0


def cmd_skills_list(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    for skill in discover_skills(config):
        print(f"{skill.name}\t{skill.description}\t{skill.path}")
    return 0


def cmd_skills_show(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    skill = find_skill(config, args.name)
    print(skill.path.read_text(encoding="utf-8"))
    return 0


def cmd_skills_run(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    result = run_skill(config, args.name, context=args.context, brain_query=args.brain_query)
    if args.print:
        print(result["prompt"])
    else:
        print(f"skill output: {result['path']}")
    return 0


def cmd_learn(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    result = learn_patterns(config, limit=args.limit)
    print(f"learning report: {result['path']}")
    print(f"brain event: {result['event_id']}")
    return 0


def cmd_research_rss(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    event_ids = ingest_rss(config, args.url, source=args.source, limit=args.limit)
    print(f"ingested rss items: {len(event_ids)}")
    for event_id in event_ids:
        print(event_id)
    return 0


def cmd_research_url(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    event_id = ingest_url(config, args.url, source=args.source)
    print(event_id)
    return 0


def cmd_paperboy_digest(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    result = build_paperboy_digest(config, query=args.query, limit=args.limit, send=args.send_discord)
    print(f"paperboy digest: {result['path']}")
    print(f"items: {result['count']}")
    print(f"discord sent: {result['discord_sent']}")
    return 0


def cmd_discord_test(args: argparse.Namespace) -> int:
    config = load_config(args.root)
    sent = discord_smoke(config, args.message)
    print(f"discord sent: {sent}")
    return 0 if sent else 1


def _write(path: Path, text: str, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        return
    path.write_text(text, encoding="utf-8")


def _copy_operator_skills(target: Path, *, overwrite: bool) -> None:
    skill_root = resources.files("hermes_operator_kit.operator_skills")
    for item in skill_root.iterdir():
        if not item.is_dir():
            continue
        skill_file = item / "SKILL.md"
        if not skill_file.is_file():
            continue
        out_dir = target / item.name
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "SKILL.md"
        if out_file.exists() and not overwrite:
            continue
        with resources.as_file(skill_file) as src:
            shutil.copyfile(src, out_file)


def _event_line(event: dict) -> str:
    return f"{event['id']}\t{event['ts']}\t{event['source']}/{event['type']}\t{event['title']}"


def _crontab(root: Path) -> str:
    return (
        f"0 13 * * * cd {root} && {root}/venv/bin/hermes-kit run-daily --root {root} >> {root}/outputs/hermes-kit.log 2>&1\n"
        f"15 13 * * * cd {root} && {root}/venv/bin/hermes-kit paperboy --root {root} digest --send-discord >> {root}/outputs/hermes-kit.log 2>&1\n"
        f"30 13 * * 1 cd {root} && {root}/venv/bin/hermes-kit learn --root {root} >> {root}/outputs/hermes-kit.log 2>&1\n"
    )


def _systemd_service(root: Path) -> str:
    return f"""[Unit]
Description=Hermes Operator Kit daily run
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory={root}
EnvironmentFile=-{root}/.env
ExecStart={root}/venv/bin/hermes-kit run-daily --root {root}
StandardOutput=append:{root}/outputs/hermes-kit.log
StandardError=append:{root}/outputs/hermes-kit.log
TimeoutStartSec=900
"""


def _systemd_timer() -> str:
    return """[Unit]
Description=Hermes Operator Kit daily timer
Requires=hermes-kit-daily.service

[Timer]
OnCalendar=*-*-* 13:00:00 UTC
Persistent=true
RandomizedDelaySec=600

[Install]
WantedBy=timers.target
"""


if __name__ == "__main__":
    raise SystemExit(main())
