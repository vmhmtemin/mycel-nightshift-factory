"""Kota paneli: hangi rol ve sağlayıcının ne kadar model çağrısı yaptığını gösterir.

Kaynaklar: state/board/*.json (konsey mesajlarının sağlayıcısı/modeli), state/log.jsonl
(Yönetici'nin Claude'a çıkışı, Usta yapımları, agent adımları). docs/quota.html yazar.
"""
from __future__ import annotations

import html
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "quota.html"


def board_usage(board_dir: Path) -> Counter:
    """(gün, rol, sağlayıcı) başına konsey mesajı sayısı."""
    c: Counter = Counter()
    for f in sorted(Path(board_dir).glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        day = f.stem[:8]
        for m in d.get("messages", []):
            prov = m.get("provider") or ("nvidia" if m.get("model") else "?")
            c[(day, m.get("role", "?"), prov)] += 1
        dec = d.get("decision", {})
        if dec.get("by"):
            c[(day, "yonetici", "claude" if dec["by"] == "claude" else "nvidia")] += 1
    return c


def log_usage(log_path: Path) -> Counter:
    """(gün, iş, sağlayıcı) başına çağrı: Usta = Claude, agent adımları = NVIDIA."""
    c: Counter = Counter()
    for line in Path(log_path).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(r, dict):
            continue
        day = str(r.get("time", ""))[:10].replace("-", "")
        ev = r.get("event")
        if ev == "pr_opened" and r.get("built_by") == "usta":
            c[(day, "usta", "claude")] += 1
        elif ev in ("apprentice_agent", "tool_trial"):
            role = "cirak" if ev == "apprentice_agent" else "kullanici-deneme"
            c[(day, role, "nvidia-agent")] += int(r.get("steps") or 0)
    return c


def render(usage: Counter) -> str:
    days = sorted({k[0] for k in usage}, reverse=True)[:14]
    by_day: dict = defaultdict(Counter)
    for (day, role, prov), n in usage.items():
        by_day[day][f"{role} · {prov}"] += n
    rows = []
    for day in days:
        cells = ", ".join(f"{html.escape(k)}: {v}" for k, v in sorted(by_day[day].items()))
        rows.append(f"<tr><td>{day[6:8]}.{day[4:6]}</td><td>{cells}</td></tr>")
    total = Counter()
    for (day, role, prov), n in usage.items():
        if day in days:
            total[prov] += n
    head = " · ".join(f"<b>{html.escape(p)}</b> {n}" for p, n in total.most_common())
    return ("<!doctype html><meta charset='utf-8'><title>Mycel kota</title>"
            "<style>body{font:14px system-ui;background:#111;color:#ddd;padding:24px}"
            "td{padding:6px 10px;border-bottom:1px solid #333;vertical-align:top}</style>"
            f"<h1>Kota</h1><p>Son 14 gün: {head or 'kayıt yok'}</p>"
            f"<table>{''.join(rows)}</table>"
            "<p style='color:#888'>Usta = Claude kotası. nvidia-agent = Docker'daki agent adımı.</p>")


def main() -> int:
    usage = board_usage(ROOT / "state" / "board") + log_usage(ROOT / "state" / "log.jsonl")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(usage), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
