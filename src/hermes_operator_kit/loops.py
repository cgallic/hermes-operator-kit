from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

from .brain import BrainStore
from .config import OperatorConfig
from .notify import send_discord


def ingest_rss(config: OperatorConfig, url: str, *, source: str = "research/rss", limit: int = 10) -> list[str]:
    data = _fetch(url)
    root = ET.fromstring(data)
    channel_title = _text(root.find("./channel/title")) or url
    event_ids = []
    for item in root.findall("./channel/item")[:limit]:
        title = _text(item.find("title")) or "Untitled item"
        link = _text(item.find("link"))
        description = _clean(_text(item.find("description")))
        published = _text(item.find("pubDate"))
        event_ids.append(
            BrainStore(config.brain_db_path).add_event(
                source=source,
                type="research/article",
                title=title,
                content=description,
                payload={"url": link, "feed": url, "feed_title": channel_title, "published": published},
            )
        )
    return event_ids


def ingest_url(config: OperatorConfig, url: str, *, source: str = "research/url") -> str:
    data = _fetch(url).decode("utf-8", errors="replace")
    title = _extract_title(data) or url
    text = _clean(re.sub(r"<script.*?</script>|<style.*?</style>", " ", data, flags=re.I | re.S))
    text = _clean(re.sub(r"<[^>]+>", " ", text))[:12000]
    return BrainStore(config.brain_db_path).add_event(
        source=source,
        type="research/page",
        title=title,
        content=text,
        payload={"url": url},
    )


def build_paperboy_digest(config: OperatorConfig, *, query: str = "", limit: int = 12, send: bool = False) -> dict[str, Any]:
    brain = BrainStore(config.brain_db_path)
    events = brain.search(query, limit=limit) if query else brain.list_events(limit=limit)
    events = [event for event in events if event["type"].startswith("research/") or event["type"].startswith("signal/")]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = config.root / "outputs" / "paperboy"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{stamp}.md"
    text = _paperboy_markdown(config, events)
    out_path.write_text(text, encoding="utf-8")
    event_id = brain.add_event(
        source="hermes-operator-kit",
        type="paperboy/digest",
        title=f"Paperboy digest {stamp}",
        content=text,
        payload={"path": str(out_path), "query": query, "count": len(events)},
    )
    discord_sent = send_discord(_discord_digest_summary(config, events), env_name=config.discord_webhook_env) if send else False
    return {"path": str(out_path), "event_id": event_id, "count": len(events), "discord_sent": discord_sent}


def learn_patterns(config: OperatorConfig, *, limit: int = 200) -> dict[str, Any]:
    brain = BrainStore(config.brain_db_path)
    events = brain.list_events(limit=limit)
    sources = Counter(event["source"] for event in events)
    types = Counter(event["type"] for event in events)
    words = Counter()
    for event in events:
        words.update(_keywords(f"{event['title']} {event['content']}"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = config.root / "outputs" / "learnings"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{stamp}.md"
    text = _learning_markdown(config, sources, types, words)
    out_path.write_text(text, encoding="utf-8")
    event_id = brain.add_event(
        source="hermes-operator-kit",
        type="learning/pattern-report",
        title=f"Learning report {stamp}",
        content=text,
        payload={"path": str(out_path), "event_count": len(events)},
    )
    return {"path": str(out_path), "event_id": event_id, "event_count": len(events)}


def discord_smoke(config: OperatorConfig, message: str) -> bool:
    return send_discord(message, env_name=config.discord_webhook_env)


def _fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-operator-kit/0.1"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return response.read()


def _text(node: ET.Element | None) -> str:
    return "" if node is None or node.text is None else node.text.strip()


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(value or "")).strip()


def _extract_title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.I | re.S)
    return _clean(match.group(1)) if match else ""


def _keywords(text: str) -> list[str]:
    stop = {"the", "and", "for", "with", "from", "that", "this", "into", "your", "you", "are", "was", "has"}
    return [word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{3,}", text.lower()) if word not in stop]


def _paperboy_markdown(config: OperatorConfig, events: list[dict[str, Any]]) -> str:
    lines = [f"# {config.business_name} Paperboy Digest", ""]
    if not events:
        lines.append("No research or signal events matched.")
    for event in events:
        payload = event.get("payload") or {}
        url = payload.get("url", "")
        lines.append(f"- **{event['title']}**")
        if url:
            lines.append(f"  Source: {url}")
        if event.get("content"):
            lines.append(f"  Note: {event['content'][:280]}")
    return "\n".join(lines).rstrip() + "\n"


def _learning_markdown(config: OperatorConfig, sources: Counter, types: Counter, words: Counter) -> str:
    lines = [
        f"# {config.business_name} Learning Report",
        "",
        "## Source Mix",
        "",
        *[f"- {name}: {count}" for name, count in sources.most_common(10)],
        "",
        "## Event Types",
        "",
        *[f"- {name}: {count}" for name, count in types.most_common(10)],
        "",
        "## Repeated Terms",
        "",
        *[f"- {name}: {count}" for name, count in words.most_common(20)],
        "",
        "## Operator Review",
        "",
        "- Promote repeated successful terms into skills or source filters.",
        "- Treat repeated source errors as setup issues before adding more automation.",
        "- Keep publish, send, and spend actions behind approval.",
    ]
    return "\n".join(lines).rstrip() + "\n"


def _discord_digest_summary(config: OperatorConfig, events: list[dict[str, Any]]) -> str:
    return f"{config.business_name} Paperboy: {len(events)} research/signal items captured. Review the generated digest on the Hermes box."
