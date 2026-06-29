# Hermes Setup Notes

This project assumes Hermes already exists on a box and Python 3.11 or newer is
available. The default examples use `~/.hermes`.

The recommended deployment shape is:

```text
~/.hermes/
  .operator-kit/
  config.toml
  .env
  brain/events.db
  skills/
  inputs/
  data/
  outputs/reports/
  outputs/skills/
  dashboard/
  deploy/
```

Install the package into `~/.hermes/.operator-kit`, initialize the operator
workspace, then choose cron or systemd.

## Existing Hermes Upgrade

```bash
cd ~/.hermes
python3 -m venv .operator-kit
. .operator-kit/bin/activate
pip install git+https://github.com/cgallic/hermes-operator-kit.git
hermes-kit init --root ~/.hermes --business "Your Business" --site example.com
hermes-kit doctor --root ~/.hermes
```

## Cron

```bash
crontab -e
```

Paste the generated lines from `~/.hermes/deploy/crontab.sample`.

## Systemd

```bash
sudo cp ~/.hermes/deploy/hermes-kit-daily.service /etc/systemd/system/
sudo cp ~/.hermes/deploy/hermes-kit-daily.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-kit-daily.timer
systemctl list-timers | grep hermes-kit
```

## First Live Check

```bash
hermes-kit doctor --root ~/.hermes
hermes-kit run-daily --root ~/.hermes --dry-run
hermes-kit run-daily --root ~/.hermes
hermes-kit brain --root ~/.hermes search report
hermes-kit skills --root ~/.hermes list
hermes-kit learn --root ~/.hermes
hermes-kit paperboy --root ~/.hermes digest
```

If `DISCORD_WEBHOOK_URL` is unset, notification is skipped.

## Mapping To A Full Hermes Setup

Full Hermes has three extra directories in addition to analytics scripts:

- `~/.hermes/external-skills`: synced `SKILL.md` folders
- `~/.hermes/brain-pending`: queued writes for a larger Brain
- `/opt/shared-agent-memory`: Git-synced decisions, incidents, learnings, and active work

This kit packages those ideas in portable form:

- `skills/` is the open skills registry
- `brain/events.db` is the local event log
- `outputs/skills/` is the generated operator work area
- `outputs/reports/` is the append-only report trail
