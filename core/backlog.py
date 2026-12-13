"""Backlog: yazılacak araçların listesi (state/backlog.json).

Durumlar: pending -> in_review (PR açıldı) -> done (merge edildi)
          pending -> blocked (deneme hakkı bitti)
          done -> pending (araç kullanımda bozuldu, düzeltme için yeniden açıldı)
"""

from __future__ import annotations

import re
from pathlib import Path

from core.config import STATE_DIR, load_json, save_json

BACKLOG_PATH = STATE_DIR / "backlog.json"
TRACKS = ("self", "gift", "money")


def slugify(text: str) -> str:
    text = text.lower().translate(str.maketrans("çğıöşü", "cgiosu"))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40] or "arac"


def clean_deps(deps, own_slug: str) -> list[str]:
    """Bağımlılık listesini slug'lara çevirir (kendine bağımlılık olmaz)."""
    if not isinstance(deps, list):
        return []
    return [d for d in (slugify(str(x)) for x in deps) if d and d != own_slug][:3]


class Backlog:
    def __init__(self, path: Path = BACKLOG_PATH):
        self.path = path
        self.items: list[dict] = load_json(path, [])

    def save(self) -> None:
        save_json(self.path, self.items)

    def get(self, slug: str) -> dict | None:
        return next((i for i in self.items if i["slug"] == slug), None)

    def add(self, idea: dict) -> bool:
        """Yeni fikir ekler. Aynı slug varsa eklemez. Eklendiyse True."""
        slug = slugify(idea.get("slug") or idea.get("title", ""))
        if self.get(slug):
            return False
        self.items.append({
            "slug": slug,
            "title": idea.get("title", slug),
            "why": idea.get("why", ""),
            "spec": idea.get("spec", ""),
            "priority": max(1, min(5, int(idea.get("priority", 3) or 3))),
            "track": idea.get("track") if idea.get("track") in TRACKS else "self",
            "status": "pending",
            "attempts": 0,
            "source": idea.get("source", "council"),
            "depends_on": clean_deps(idea.get("depends_on"), slug),
        })
        return True

    def revise(self, idea: dict) -> bool:
        """Bekleyen bir işin kapsamını/önceliğini Yönetici kararına göre günceller.

        Sadece 'pending' işler güncellenir; kapsam değiştiyse eski plan silinir (Düşünür yeniden yazar).
        """
        item = self.get(slugify(idea.get("slug") or idea.get("title", "")))
        if not item or item["status"] != "pending":
            return False
        changed = False
        if idea.get("spec") and idea["spec"] != item.get("spec"):
            item["spec"] = idea["spec"]
            item.pop("plan", None)
            changed = True
        if isinstance(idea.get("depends_on"), list):
            deps = clean_deps(idea["depends_on"], item["slug"])
            changed = changed or deps != item.get("depends_on", [])
            item["depends_on"] = deps
        if idea.get("priority"):
            pr = max(1, min(5, int(idea["priority"])))
            changed = changed or pr != item["priority"]
            item["priority"] = pr
        return changed

    def reopen(self, slug: str, spec: str, priority: int = 4) -> bool:
        """Bitmiş (done) bir aracın işini düzeltme için yeniden açar. Açıldıysa True.

        Yapım aynı tools/<slug>/ klasörüne yazar; Çırak ve Usta mevcut dosyaları görür.
        """
        item = self.get(slug)
        if not item or item["status"] != "done":
            return False
        item.update(status="pending", attempts=0, spec=spec, priority=max(1, min(5, priority)),
                    reopened=item.get("reopened", 0) + 1)
        for key in ("plan", "pr", "apprentice_error", "built_by"):
            item.pop(key, None)
        return True

    def ready(self, item: dict) -> bool:
        """Bağımlı olduğu bütün işler bitti (merge edildi) mi?"""
        return all((self.get(d) or {}).get("status") == "done" for d in item.get("depends_on", []))

    def next_pending(self) -> dict | None:
        """Bağımlılıkları bitmiş, en yüksek öncelikli (5 en yüksek) bekleyen iş."""
        pending = [i for i in self.items if i["status"] == "pending" and self.ready(i)]
        return max(pending, key=lambda i: i["priority"], default=None)
