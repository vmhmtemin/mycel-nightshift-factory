"""Agent'ların yazdığı kodu çalıştırırken çekirdeği koruyan iki önlem.

1. safe_env(): Alt süreçler (testler, hook'lar, Claude Code) anahtarsız bir ortamda çalışır.
   NVIDIA, Resend ve GitHub anahtarları sadece çekirdeğin kendi Python sürecinde kalır.
2. protect_state(): Çekirdeğin durum dosyaları (bütçe, günlük, backlog, konsey kayıtları)
   alt süreç öncesi kopyalanır; bir araç bunlara dokunursa değişiklik geri alınır ve
   günlüğe "state_tampered" olarak yazılır.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from core import log
from core.config import STATE_DIR

# Alt süreçlere geçen ortam değişkenleri (beyaz liste). Anahtar/token içeren hiçbir şey yok.
SAFE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TERM", "USER", "SHELL",
                 "PYTHONPATH", "PYTHONIOENCODING", "CI", "GITHUB_EVENT_NAME")


def safe_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Anahtarsız ortam. extra ile sadece gerçekten gereken tek bir şey eklenir."""
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env.update(extra or {})
    return env


def protected_files() -> list[Path]:
    """Sadece çekirdeğin yazabileceği durum dosyaları."""
    files = [STATE_DIR / n for n in ("budget.json", "log.jsonl", "backlog.json", "usage.json")]
    board = STATE_DIR / "board"
    if board.exists():
        files += sorted(board.glob("*.json"))
    return files


def _snapshot() -> dict[Path, bytes | None]:
    return {p: (p.read_bytes() if p.exists() else None) for p in protected_files()}


@contextmanager
def protect_state(who: str):
    """İçinde çalışan alt süreç çekirdek durum dosyalarını değiştirirse geri alır."""
    before = _snapshot()
    try:
        yield
    finally:
        after = _snapshot()
        touched = []
        for path in set(before) | set(after):
            if before.get(path) != after.get(path):
                touched.append(str(path.relative_to(STATE_DIR.parent)))
                if before.get(path) is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(before[path])
        if touched:
            log.write("state_tampered", by=who, files=sorted(touched))
