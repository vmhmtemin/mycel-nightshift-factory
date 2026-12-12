"""Hata özeti: state/log.jsonl'i salt okunur okuyup başarısızlıkları özetler."""
import json
import sys
from pathlib import Path

BILINMIYOR = "bilinmiyor"
SAHIP = {"apprentice": "Çırak", "master": "Usta"}


def _get(rec, *keys):
    """İlk dolu alanı döndürür; yoksa 'bilinmiyor'."""
    for k in keys:
        v = rec.get(k)
        if v not in (None, ""):
            return str(v)
    return BILINMIYOR


def _group(rows):
    """(anahtar, tarih) listesinden {anahtar: [sayı, son tarih]} üretir."""
    out = {}
    for key, ts in rows:
        c = out.setdefault(key, [0, ""])
        c[0] += 1
        if ts != BILINMIYOR and ts > c[1]:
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
        elif ev == "pr_opened":
            owner[who(r)] = SAHIP.get(r.get("built_by"), BILINMIYOR)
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


if __name__ == "__main__":
    print(summarize(sys.argv[1] if len(sys.argv) > 1 else "state/log.jsonl"), end="")
