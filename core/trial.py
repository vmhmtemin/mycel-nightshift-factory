"""Kullanıcı'nın araç deneme turu: merge edilmiş araçları agent döngüsüyle gerçekten kullanır.

Konsey kararını verdikten sonra çalışır (konseyden önce çalışınca NVIDIA'nın dakika sınırına
takılıp konseyi aksatabiliyordu); notu bir sonraki tur görür. Son denemeden beri dosyaları değişen (ya da hiç denenmemiş) araçlardan
en fazla `trials_per_council` tanesini seçer. Agent aracı salt okunur depoda çalıştırır, testlerini
koşar, kenar durumları dener ve kısa bir not yazar. Not state/usage.json'a girer; konsey
`tool_usage` içinde görür.
"""

from __future__ import annotations

import hashlib

from core import agent, log, usage
from core.budget import Budget
from core.config import TOOLS_DIR


def tool_hash(slug: str) -> str:
    h = hashlib.sha256()
    for p in sorted((TOOLS_DIR / slug).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(p.relative_to(TOOLS_DIR).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def pick(limit: int) -> list[str]:
    """Denenecek araçlar: önce hiç denenmemişler, sonra en eski denenmiş olanlar."""
    data = usage.load()["tools"]
    due = []
    for slug in usage.merged_tools():
        trial = data.get(slug, {}).get("trial") or {}
        if trial.get("hash") != tool_hash(slug):
            due.append((trial.get("time", ""), slug))
    return [slug for _, slug in sorted(due)][:limit]


def run_trials(cfg: dict, budget: Budget, runner=None) -> list[dict]:
    """Deneme turunu çalıştırır. runner testlerde agent.run yerine geçer."""
    a = agent.settings(cfg)
    n = a.get("trials_per_council", 2)
    steps = a.get("trial_steps", 12)
    if n <= 0:
        return []
    if runner is None:
        reason = agent.unavailable_reason(cfg)
        if reason:
            log.write("trial_skipped", reason=reason)
            return []
        runner = agent.run
    results = []
    for slug in pick(n):
        if budget.agent_left() < steps:
            log.write("trial_skipped", item=slug, reason="günlük agent hakkı yetmiyor")
            break
        task = agent.prompt("kullanici_trial", slug=slug)
        res = runner(task, cfg, budget, step_limit=steps)
        trial = {"hash": tool_hash(slug), "time": log.now_iso(), "status": res["status"],
                 "steps": res["steps"], "seconds": res["seconds"], "note": res["note"][:1500],
                 "commands": [c[:120] for c in res.get("commands", [])][-12:]}
        usage.set_trial(slug, trial)
        log.write("tool_trial", item=slug, status=res["status"], steps=res["steps"],
                  seconds=res["seconds"], model=res.get("model"))
        results.append({"slug": slug, **trial})
    return results
