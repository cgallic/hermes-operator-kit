from __future__ import annotations

import json
import logging
import os
from urllib import error, request

logger = logging.getLogger(__name__)


def send_discord(text: str, *, env_name: str = "DISCORD_WEBHOOK_URL") -> bool:
    webhook_url = os.getenv(env_name)
    if not webhook_url:
        logger.info("%s is not set; skipping Discord notification.", env_name)
        return False

    payload = json.dumps({"content": text[:1900]}).encode("utf-8")
    req = request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=10) as response:
            return 200 <= response.status < 300
    except (TimeoutError, error.URLError) as exc:
        logger.warning("Discord notification failed: %s", exc)
        return False

