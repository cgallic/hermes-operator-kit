# Hermes Operator Kit

An open-source operator layer for people who already have Hermes installed.

The goal is to bring an existing Hermes box closer to Connor's operating level:
skills, Brain-backed memory, self-learning loops, research capture, paperboy
digests, Discord visibility, and approval-gated action queues.

It does not ship private hostnames, credentials, product data, browser sessions,
or publishing drivers. It gives viewers the public spine:

- a local Brain event store for durable memory
- a folder-based skills registry using `SKILL.md`
- self-learning reports from recent Brain events
- research and RSS ingestion into Brain
- paperboy digests for research/signal review
- source adapters collect JSON from files or commands
- guardrails convert noisy metrics into reviewable signals
- reports are written as Markdown and JSON
- real-world actions are staged into a durable SQLite queue
- human approval is separate from action generation
- Discord notifications are optional and never block the run
- cron and systemd templates are generated for a Hermes-style VPS

The default posture is review-only. This package drafts, captures, digests, and
queues. It does not send emails, spend money, publish posts, or mutate external
systems beyond an optional Discord webhook notification.

## Quick Start

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .

hermes-kit init --root ./demo-hermes --business "Example Co" --site example.com
hermes-kit doctor --root ./demo-hermes
hermes-kit run-daily --root ./demo-hermes
hermes-kit learn --root ./demo-hermes
hermes-kit paperboy --root ./demo-hermes digest
hermes-kit dashboard --root ./demo-hermes
hermes-kit actions --root ./demo-hermes list
hermes-kit brain --root ./demo-hermes search traffic
hermes-kit skills --root ./demo-hermes list
hermes-kit skills --root ./demo-hermes run daily-brief
```

Open `./demo-hermes/dashboard/index.html` after the dashboard command.

## Existing Hermes Install

```bash
cd ~/.hermes
python3 -m venv .operator-kit
. .operator-kit/bin/activate
pip install git+https://github.com/cgallic/hermes-operator-kit.git

hermes-kit init \
  --root ~/.hermes \
  --business "Example Co" \
  --site example.com

cp ~/.hermes/.env.example ~/.hermes/.env
hermes-kit doctor --root ~/.hermes
```

Then install either:

- `~/.hermes/deploy/hermes-kit-daily.service`
- `~/.hermes/deploy/hermes-kit-daily.timer`

or copy the line from `~/.hermes/deploy/crontab.sample`.

## What Viewers Should Understand

This repo is not the private Kai CMO. It is the open upgrade kit for the
operating pattern:

```text
sources -> Brain events -> skills -> proposed actions -> operator decisions -> learning reports -> better defaults
```

That loop is the product. The scripts are intentionally boring so a viewer can
read them, run them, and adapt them.

## Adapter Contract

Each source in `config.toml` returns JSON. A source can be a local JSON file or
a command. Command adapters make OAuth simple: keep OAuth and refresh-token
handling in the tool that already owns it, then have this package call that tool
and parse its JSON output.

Example:

```toml
[[sources]]
name = "search_console"
type = "command"
command = "~/.hermes/.operator-kit/bin/python scripts/gsc_summary.py --site example.com --json"
required = false
timeout_seconds = 60
```

Useful payload fields:

- `traffic_drop_pct`
- `lead_drop_pct`
- `mrr`
- `active_subscriptions`
- `past_due_subscriptions`
- `opportunities = [{ query, page, impressions, clicks, position, ctr }]`
- `alerts = [{ severity, title, detail }]`

Unknown fields are preserved in the JSON report.

## Safety Model

Actions are durable rows, not blocked tool calls. A daily run can stage a
proposal and exit. A human approves or rejects it later. Workers can be built on
top of this queue, but the operator kit intentionally stops before execution.

An action without a `source_ref` is treated as unverified. The queue records it,
but downstream executors should refuse to run it.

## Skills And Brain

Hermes-style setups need memory plus reusable skills. `init` creates:

```text
brain/events.db
skills/daily-brief/SKILL.md
skills/content-opportunity/SKILL.md
skills/outreach-draft/SKILL.md
skills/weekly-patterns/SKILL.md
```

The local Brain is a small SQLite event log, not a clone of any private Brain
database. Daily runs append report, signal, and action events. Skills can be
listed, shown, and rendered into operator prompts with recent Brain context.

```bash
hermes-kit brain --root ./demo-hermes add --source operator --type note --title "Positioning note" --content "Lead with missed revenue."
hermes-kit brain --root ./demo-hermes search "missed revenue"
hermes-kit skills --root ./demo-hermes run content-opportunity --context "Write from this week's search opportunities."
```

## Files Created By `init`

```text
config.toml
.env.example
inputs/sample-signals.json
data/actions.db
brain/events.db
skills/
outputs/reports/
outputs/skills/
dashboard/index.html
deploy/crontab.sample
deploy/hermes-kit-daily.service
deploy/hermes-kit-daily.timer
```


---

*Built and maintained by [Connor Gallic](https://pr.linkedin.com/in/cgallic) — connect on LinkedIn.*
