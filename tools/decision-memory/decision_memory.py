"""Karar hafızası: reddedilen/iptal edilen backlog fikirlerini indeksler ve yeni önerilerle eşleştirir.

Salt okunur: yalnızca state/backlog.json okunur, hiçbir şey yazılmaz, ağ kullanılmaz.
Kullanım: python tools/decision-memory/decision_memory.py <slug> "<başlık>" ["<spec>"]
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import TypedDict

ARCHIVED = ("rejected", "cancelled")
TITLE_SIMILARITY = 0.85
MIN_SHARED = 3        # en az bu kadar ortak anahtar kelime
MIN_RATIO = 0.5       # ortak / küçük kümenin boyutu
STOPWORDS = {
    "için", "olan", "gibi", "daha", "veya", "ile", "değil", "kadar", "sadece", "yalnızca",
    "bir", "bu", "şu", "ama", "çok", "her", "ancak", "çünkü", "sonra", "önce", "olarak",
    "mehmet", "iptal", "etti", "reddetti", "dosya", "araç", "aracı", "state", "tools",
    "yapım", "testler", "readme", "ağsız", "python",
}


class Decision(TypedDict):
    slug: str
    title: str
    reason: str
    date: str
    status: str
    spec: str


def normalize_text(text: str) -> str:
    """Küçük harfe çevirir, noktalamayı temizler, boşlukları sadeleştirir."""
    text = (text or "").replace("İ", "i").replace("I", "ı").lower()
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"[^\w]+", " ", text).strip()


def decision_keywords(text: str) -> set[str]:
    """Metinden anlamlı anahtar kelimeleri çıkarır (kısa ve dolgu sözcükler atılır)."""
    return {w for w in normalize_text(text).split()
            if len(w) >= 4 and w not in STOPWORDS and not w.isdigit()}


def _date_of(item: dict) -> str:
    """Tarihi 'date' alanından ya da source ('council:YYYYMMDD-HHMM') değerinden türetir."""
    if item.get("date"):
        return str(item["date"])
    m = re.search(r"(\d{4})(\d{2})(\d{2})", str(item.get("source", "")))
    return f"{m[1]}-{m[2]}-{m[3]}" if m else ""


def load_decisions(path: str | Path = "state/backlog.json") -> list[Decision]:
    """backlog.json içindeki rejected/cancelled kayıtları Decision listesine çevirir."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    out: list[Decision] = []
    for item in data:
        if not isinstance(item, dict) or item.get("status") not in ARCHIVED:
            continue
        out.append({
            "slug": str(item.get("slug", "")),
            "title": str(item.get("title", "")),
            "reason": str(item.get("note") or item.get("reason") or item.get("why") or ""),
            "date": _date_of(item),
            "status": item["status"],
            "spec": str(item.get("spec", "")),
        })
    return out


def _overlap(a: set[str], b: set[str]) -> bool:
    """İki anahtar kelime kümesi eşiği geçecek kadar örtüşüyor mu?"""
    shared = len(a & b)
    return shared >= MIN_SHARED and shared / min(len(a), len(b)) >= MIN_RATIO


def match_decision(proposal: dict, decisions: list[Decision]) -> Decision | None:
    """Öneriyle eşleşen ilk arşiv kaydını döndürür; yoksa None."""
    slug = normalize_text(proposal.get("slug", ""))
    title = normalize_text(proposal.get("title", ""))
    spec = proposal.get("spec", "") or ""
    p_all = decision_keywords(f"{proposal.get('title', '')} {spec} {proposal.get('why', '')}")
    p_spec = decision_keywords(spec)
    for d in decisions:
        if slug and slug == normalize_text(d["slug"]):
            return d
        if title and SequenceMatcher(None, title, normalize_text(d["title"])).ratio() >= TITLE_SIMILARITY:
            return d
        reason_kw = decision_keywords(d["reason"])
        if reason_kw and p_all and _overlap(reason_kw, p_all):
            return d
        spec_kw = decision_keywords(d.get("spec", ""))
        if spec_kw and p_spec and _overlap(spec_kw, p_spec):
            return d
    return None


def main(argv: list[str]) -> int:
    """CLI: eşleşme varsa eski ret gerekçesini yazdırır (çıkış kodu 1), yoksa 0."""
    if len(argv) < 3:
        print(__doc__)
        return 2
    proposal = {"slug": argv[1], "title": argv[2], "spec": argv[3] if len(argv) > 3 else ""}
    hit = match_decision(proposal, load_decisions())
    if not hit:
        print("Eşleşme yok.")
        return 0
    print(f"ESKİ KARAR [{hit['status']}] {hit['slug']} — {hit['title']} ({hit['date']})\nGerekçe: {hit['reason']}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
