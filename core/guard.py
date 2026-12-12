"""Çekirdek koruması: agent'ın değiştirdiği dosyalar korunan yollara dokunuyor mu?

Hem döngü içinde (commit'ten önce) hem de her PR'da (guard.yml) çalışır.
Kullanım: python -m core.guard origin/main
"""

from __future__ import annotations

import subprocess
import sys

from core.config import load_config


def changed_files(base: str) -> list[str]:
    """base ile çalışma ağacı arasında değişen (izlenmeyenler dahil) dosyalar."""
    diff = subprocess.run(
        ["git", "diff", "--name-only", base],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    return sorted(set(diff + untracked))


def violations(files: list[str], protected: list[str]) -> list[str]:
    """Korunan bir yolla başlayan dosyaları döndürür."""
    return [f for f in files if any(f == p or f.startswith(p) for p in protected)]


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    bad = violations(changed_files(base), load_config()["protected_paths"])
    if bad:
        print("Korunan dosyalar değişmiş:\n  " + "\n  ".join(bad))
        return 1
    print("Guard: korunan dosyalara dokunulmamış.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
