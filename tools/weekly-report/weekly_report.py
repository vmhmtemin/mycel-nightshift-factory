"""Haftalık rapor: son 7 günün olaylarını state/log.jsonl'den özetler, state/weekly.md'ye yazar.

Kullanım: python tools/weekly-report/weekly_report.py [--stdout]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "state" / "weekly.md"
WHO = {"cirak": "Çırak", "usta": "Usta"}


def _time(rec: dict) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(rec.get("time", "")).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def load(path: Path) -> list[dict]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def report(records: list[dict], now: datetime) -> str:
    """Son 7 günün özeti (markdown)."""
    since = now - timedelta(days=7)
    week = [r for r in records if (_time(r) or since) > since]
    ev = Counter(r.get("event") for r in week)
    prs = [r for r in week if r.get("event") == "pr_opened"]
    fails = [r for r in week if r.get("event") == "build_failed"]
    added = [s for r in week if r.get("event") == "council_done" for s in r.get("added", [])]
    by_claude = sum(1 for r in week if r.get("event") == "council_done" and r.get("by") == "claude")
    L = [f"# Haftalık rapor ({since:%d.%m} – {now:%d.%m})", ""]
    L.append(f"- Konsey turu: {ev['council_done']} (Yönetici Claude'a çıktı: {by_claude})")
    L.append(f"- Yapım: {ev['build_started']} başladı, {len(prs)} PR açıldı, {len(fails)} başarısız")
    L.append(f"- Çırak → Usta devri: {ev['apprentice_handoff']}")
    L.append(f"- Konseyin eklediği yeni iş: {len(added)}" + (f" ({', '.join(added)})" if added else ""))
    L.append(f"- Araç denemesi: {ev['tool_trial']}, hook hatası: {ev['hook_failed']}")
    if prs:
        L += ["", "## Açılan PR'lar", ""]
        L += [f"- {r.get('item')}: {WHO.get(str(r.get('built_by')), '?')} — {r.get('url', '')}" for r in prs]
    if fails:
        L += ["", "## Başarısız yapımlar", ""]
        L += [f"- {r.get('item')}: {str(r.get('reason', ''))[:120]}" for r in fails]
    return "\n".join(L) + "\n"


def main(argv: list[str]) -> int:
    text = report(load(ROOT / "state" / "log.jsonl"), datetime.now(timezone.utc))
    if "--stdout" in argv:
        print(text, end="")
    else:
        OUT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
