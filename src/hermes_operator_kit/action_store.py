from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


STATES = ("proposed", "approved", "executing", "done", "failed", "rejected", "expired")
TERMINAL_STATES = ("done", "failed", "rejected", "expired")
JSON_FIELDS = ("source_ref", "proposal", "worklog", "result")

SCHEMA = """
CREATE TABLE IF NOT EXISTS actions (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    kind        TEXT NOT NULL,
    source_ref  TEXT,
    proposal    TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'proposed',
    sla_minutes INTEGER NOT NULL DEFAULT 1440,
    worklog     TEXT,
    result      TEXT,
    actor       TEXT
);
CREATE INDEX IF NOT EXISTS idx_actions_state ON actions(state);
CREATE INDEX IF NOT EXISTS idx_actions_kind ON actions(kind);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _dump(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    for field in JSON_FIELDS:
        if data.get(field):
            try:
                data[field] = json.loads(data[field])
            except (json.JSONDecodeError, TypeError):
                pass
    return data


class ActionStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def stage(
        self,
        *,
        kind: str,
        proposal: dict[str, Any],
        source_ref: dict[str, Any] | None,
        sla_minutes: int = 1440,
        actor: str = "agent",
        note: str = "",
    ) -> str:
        action_id = f"act-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}"
        worklog = [{"ts": utc_now(), "who": actor, "action": "stage", "note": note or f"staged {kind}"}]
        self.conn.execute(
            "INSERT INTO actions (id,created_at,updated_at,kind,source_ref,proposal,state,sla_minutes,worklog,result,actor) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                action_id,
                utc_now(),
                utc_now(),
                kind,
                _dump(source_ref),
                _dump(proposal),
                "proposed",
                int(sla_minutes),
                _dump(worklog),
                None,
                actor,
            ),
        )
        self.conn.commit()
        return action_id

    def get(self, action_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
        return _row(row) if row else None

    def list(self, state: str | None = None, *, include_terminal: bool = True) -> list[dict[str, Any]]:
        if state:
            rows = self.conn.execute(
                "SELECT * FROM actions WHERE state=? ORDER BY created_at DESC",
                (state,),
            ).fetchall()
        elif include_terminal:
            rows = self.conn.execute("SELECT * FROM actions ORDER BY created_at DESC").fetchall()
        else:
            placeholders = ",".join("?" for _ in TERMINAL_STATES)
            rows = self.conn.execute(
                f"SELECT * FROM actions WHERE state NOT IN ({placeholders}) ORDER BY created_at DESC",
                TERMINAL_STATES,
            ).fetchall()
        return [_row(row) for row in rows]

    def set_state(
        self,
        action_id: str,
        state: str,
        *,
        who: str = "operator",
        note: str = "",
        result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if state not in STATES:
            raise ValueError(f"bad state: {state}")
        current = self.get(action_id)
        if not current:
            raise KeyError(action_id)
        worklog = list(current.get("worklog") or [])
        worklog.append({"ts": utc_now(), "who": who, "action": f"->{state}", "note": note or state})
        fields: dict[str, Any] = {"state": state, "updated_at": utc_now(), "worklog": _dump(worklog[-50:])}
        if result is not None:
            fields["result"] = _dump(result)
        assignments = ",".join(f"{key}=?" for key in fields)
        self.conn.execute(
            f"UPDATE actions SET {assignments} WHERE id=?",
            (*fields.values(), action_id),
        )
        self.conn.commit()
        updated = self.get(action_id)
        if updated is None:
            raise KeyError(action_id)
        return updated

