"""Mycel'in günlüğü: her olay state/log.jsonl dosyasına tek satır olarak eklenir.

Bu dosya Mycel Log panelinin ham verisidir. Satırlar silinmez, sadece eklenir.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from core.config import STATE_DIR

LOG_PATH = STATE_DIR / "log.jsonl"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(event: str, path: Path | None = None, **fields) -> dict:
    """Bir olay kaydeder. Örnek: write("build_failed", item="log-panel", reason="tests")."""
    path = path or LOG_PATH
    entry = {"time": now_iso(), "event": event, **fields}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"[mycel] {event}: {fields}")
    return entry


def tail(n: int, path: Path | None = None) -> list[dict]:
    """Son n kaydı döndürür (konsey bunları okur)."""
    path = path or LOG_PATH
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines[-n:] if line.strip()]
