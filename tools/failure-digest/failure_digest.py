"""Hata özeti: state/log.jsonl'i salt okunur okuyup başarısızlıkları özetler."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BILINMIYOR = "bilinmiyor"
SAHIP = {"cirak": "Çırak", "usta": "Usta", "apprentice": "Çırak", "master": "Usta"}
OUT = Path(__file__).resolve().parents[2] / "state" / "failures.md"


def _get(rec, *keys):
    """İlk dolu alanı döndürür; yoksa 'bilinmiyor'."""
    for k in keys:
        v = rec.get(k)
        if v not in (None, ""):
            return str(v)
    return BILINMIYOR


def _parse_ts(value: str):
    """ISO zamanı güvenle çözümler; bozuk değer (örn. '2026-01-9') None olur."""
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _group(rows):
    """(anahtar, tarih) listesinden {anahtar: [sayı, son tarih]} üretir."""
    out = {}
    for key, ts in rows:
        c = out.setdefault(key, [0, ""])
        c[0] += 1
        t = _parse_ts(ts)
        if t is not None and (not c[1] or t > _parse_ts(c[1])):
            c[1] = ts
    return out


def _section(title, groups, fmt):
    """Bir rapor bölümünün satırlarını üretir."""
    lines = [f"## {title}", ""]
    if not groups:
        lines.append("Kayıt yok.")
    for key in sorted(groups):
        n, last = groups[key]
        lines.append(f"- {fmt(key)} — {n} kez, son: {last or BILINMIYOR}")
    return lines + [""]


def read_records(path):
    """Log'u okur; (kayıtlar, bozuk satır sayısı) döndürür."""
    recs, bad = [], 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(r, dict):
            recs.append(r)
        else:
            bad += 1
    return recs, bad


def summarize(log_path="state/log.jsonl") -> str:
    """Log dosyasından markdown özet raporu üretir."""
    recs, bad = read_records(log_path)

    def ts(r):
        return _get(r, "timestamp", "time")

    def who(r):
        return _get(r, "tool", "item", "job")

    failed, hooks, handoff, owner = [], [], [], {}
    for r in recs:
        ev = r.get("event")
        if ev == "build_failed":
            failed.append(((who(r), _get(r, "reason", "error")), ts(r)))
        elif ev == "hook_failed":
            hooks.append(((who(r), _get(r, "stage"), _get(r, "reason", "error")), ts(r)))
        elif ev == "apprentice_handoff":
            handoff.append(((who(r),), ts(r)))
            owner.setdefault(who(r), "Usta (Çırak'tan devraldı)")
        elif ev == "pr_opened":
            name = SAHIP.get(str(r.get("built_by", "")).lower(), BILINMIYOR)
            if name == "Usta" and owner.get(who(r), "").startswith("Usta ("):
                continue  # devir bilgisi daha açıklayıcı
            owner[who(r)] = name
    L = ["# Hata özeti", ""]
    L += _section("Başarısız yapımlar (build_failed)", _group(failed),
                  lambda k: f"{k[0]}: {k[1]}")
    L += _section("Başarısız hook'lar (hook_failed)", _group(hooks),
                  lambda k: f"araç {k[0]}, aşama {k[1]}: {k[2]}")
    L += _section("Çırak → Usta devirleri (apprentice_handoff)", _group(handoff),
                  lambda k: k[0])
    L += ["## İş sahipliği (pr_opened)", ""]
    if not owner:
        L.append("Kayıt yok.")
    for job in sorted(owner):
        L.append(f"- {job}: {owner[job]}")
    L += ["", f"Bozuk satır: {bad}"]
    return "\n".join(L) + "\n"


def main(argv: list[str]) -> int:
    """Hook olarak çalışır: raporu state/failures.md'ye yazar (argüman verilirse stdout'a basar)."""
    root = Path(__file__).resolve().parents[2]
    if argv:
        print(summarize(argv[0]), end="")
        return 0
    OUT.write_text(summarize(root / "state" / "log.jsonl"), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
