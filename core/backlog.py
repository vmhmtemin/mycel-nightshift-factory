"""Backlog: yazılacak araçların listesi (state/backlog.json).

Durumlar: pending -> in_review (PR açıldı) -> done (merge edildi)
          pending -> blocked (deneme hakkı bitti)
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
        if idea.get("priority"):
            pr = max(1, min(5, int(idea["priority"])))
            changed = changed or pr != item["priority"]
            item["priority"] = pr
        return changed

    def next_pending(self) -> dict | None:
        """En yüksek öncelikli (5 en yüksek) bekleyen iş."""
        pending = [i for i in self.items if i["status"] == "pending"]
        return max(pending, key=lambda i: i["priority"], default=None)
