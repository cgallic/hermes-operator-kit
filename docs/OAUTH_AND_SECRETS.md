# OAuth And Secrets

This package does not own OAuth. That is deliberate.

Keep tokens in one of these places:

- the external adapter tool that already refreshes OAuth
- `~/.hermes/.env`
- your platform secret manager

Then expose read-only JSON to Hermes Operator Kit through a command adapter.

Example:

```toml
[[sources]]
name = "ga4"
type = "command"
command = "/opt/analytics/venv/bin/python ga4_overview.py --json"
required = false
timeout_seconds = 60
```

Rules:

- never commit `.env`
- never put access tokens in `config.toml`
- prefer read-only API scopes for reporting sources
- keep send, publish, and spend scopes outside this package until you build a
  separate reviewed executor
