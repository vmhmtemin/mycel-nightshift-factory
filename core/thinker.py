"""Düşünür: onaylanan bir işin teknik planını çıkarır (NVIDIA). Usta bu plana göre yazar.

Plan backlog'daki işin "plan" alanına yazılır. Konseyde yeni onaylanan işler için konsey
sonunda, planı olmayan eski işler için de yapımdan hemen önce çalışır.
"""

from __future__ import annotations

import json

from core import log
from core.budget import BudgetExceeded
from core.config import PROMPTS_DIR
from core.llm import NvidiaClient, extract_json

PLAN_KEYS = ("approach", "files", "interfaces", "tests", "hook", "risks")


def make_plan(nvidia: NvidiaClient, item: dict, tools: list[dict]) -> dict | None:
    """İş için plan üretir. Üretemezse None (Usta planı kendisi kurar)."""
    if not nvidia.available:
        return None
    prompt = (PROMPTS_DIR / "roles" / "dusunur.md").read_text(encoding="utf-8")
    user = json.dumps({
        "item": {k: item.get(k) for k in ("slug", "title", "track", "why", "spec")},
        "existing_tools": tools,
    }, ensure_ascii=False)
    for _ in range(2):
        try:
            data = extract_json(nvidia.chat(prompt, user))
        except BudgetExceeded:
            raise
        except Exception:
            continue
        if isinstance(data, dict) and data.get("approach"):
            plan = {k: data[k] for k in PLAN_KEYS if k in data}
            plan["summary"] = str(data.get("text", ""))[:400]
            plan["model"] = getattr(nvidia, "model", None)
            return plan
    log.write("plan_failed", item=item["slug"])
    return None


def format_plan(plan: dict | None) -> str:
    """Planı Usta'nın prompt'una girecek okunur metne çevirir."""
    if not plan:
        return "(Düşünür plan çıkaramadı; yaklaşımı kendin belirle, küçük tut.)"
    lines = [f"Yaklaşım: {plan.get('approach', '')}"]
    for f in plan.get("files") or []:
        if isinstance(f, dict):
            lines.append(f"- {f.get('path')}: {f.get('purpose')}")
    if plan.get("interfaces"):
        lines.append(f"Arayüzler: {plan['interfaces']}")
    for t in plan.get("tests") or []:
        lines.append(f"Test: {t}")
    if plan.get("hook"):
        lines.append("hook.json ekle (her turdan sonra çalışsın).")
    if plan.get("risks"):
        lines.append(f"Dikkat: {plan['risks']}")
    return "\n".join(lines)
