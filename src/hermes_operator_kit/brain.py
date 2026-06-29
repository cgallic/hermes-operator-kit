from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id           TEXT PRIMARY KEY,
    ts           TEXT NOT NULL,
    source       TEXT NOT NULL,
    type         TEXT NOT NULL,
    title        TEXT NOT NULL,
    content      TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_source_type ON events(source, type);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BrainStore:
    """Small local Brain-compatible event log."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def add_event(
        self,
        *,
        source: str,
        type: str,
        title: str,
        content: str = "",
        payload: dict[str, Any] | None = None,
        ts: str | None = None,
    ) -> str:
        event_id = f"evt-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:8]}"
        self.conn.execute(
            "INSERT INTO events (id, ts, source, type, title, content, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                ts or _now(),
                source,
                type,
                title,
                content,
                json.dumps(payload or {}, ensure_ascii=True, sort_keys=True),
            ),
        )
        self.conn.commit()
        return event_id

    def list_events(self, *, limit: int = 20, source: str = "", type: str = "") -> list[dict[str, Any]]:
        where = []
        params: list[Any] = []
        if source:
            where.append("source = ?")
            params.append(source)
        if type:
            where.append("type = ?")
            params.append(type)
        where_sql = " WHERE " + " AND ".join(where) if where else ""
        rows = self.conn.execute(
            f"SELECT * FROM events{where_sql} ORDER BY ts DESC LIMIT ?",
            (*params, int(limit)),
        ).fetchall()
        return [_row(row) for row in rows]

    def search(self, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        term = f"%{query}%"
        rows = self.conn.execute(
            "SELECT * FROM events WHERE title LIKE ? OR content LIKE ? OR payload_json LIKE ? ORDER BY ts DESC LIMIT ?",
            (term, term, term, int(limit)),
        ).fetchall()
        return [_row(row) for row in rows]

    def ingest_file(self, path: Path | str, *, source: str, type: str = "document") -> str:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8")
        return self.add_event(
            source=source,
            type=type,
            title=file_path.name,
            content=text,
            payload={"path": str(file_path)},
        )


def _row(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_payload = data.pop("payload_json", "{}")
    try:
        data["payload"] = json.loads(raw_payload or "{}")
    except json.JSONDecodeError:
        data["payload"] = {"raw": raw_payload}
    return data

