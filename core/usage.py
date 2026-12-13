"""Kullanım kaydı: merge edilmiş araçlar gerçekten çalışıyor mu?

Her hook çalıştırması (ve sonraki aşamada agent denemeleri) state/usage.json'a yazılır:
ne zaman, hangi turdan sonra, başarılı mı, kaç saniye sürdü, çıktının sonu.
Konsey bu özeti `tool_usage` alanında görür; böylece araçları sadece README'den değil,
gerçek çalıştırma sonuçlarından tanır.

Üst üste `BROKEN_STREAK` kez hata veren bir aracın backlog işi bir kez yeniden açılır
(status pending, kapsam "hatayı düzelt"), sıradaki yapımda Çırak/Usta düzeltir.
"""

from __future__ import annotations

from core import log
from core.config import STATE_DIR, TOOLS_DIR, load_json, save_json

USAGE_PATH = STATE_DIR / "usage.json"
KEEP_RUNS = 10          # araç başına saklanan son çalıştırma
OUTPUT_TAIL = 400       # saklanan çıktı uzunluğu
BROKEN_STREAK = 3       # bu kadar üst üste hata = bozuk


def load(path=None) -> dict:
    data = load_json(path or USAGE_PATH, {})
    data.setdefault("tools", {})
    return data


def record(slug: str, stage: str, ok: bool, seconds: float, output: str = "",
           kind: str = "hook", path=None) -> dict:
    """Bir çalıştırmayı kaydeder ve aracın güncel kaydını döndürür."""
    path = path or USAGE_PATH
    data = load(path)
    tool = data["tools"].setdefault(slug, {"runs": [], "fail_streak": 0})
    tool["runs"] = (tool["runs"] + [{
        "time": log.now_iso(), "stage": stage, "kind": kind, "ok": bool(ok),
        "seconds": round(float(seconds), 1), "output": (output or "")[-OUTPUT_TAIL:],
    }])[-KEEP_RUNS:]
    if ok:
        tool["fail_streak"] = 0
        tool["last_ok"] = tool["runs"][-1]["time"]
        tool.pop("reopened", None)  # düzeldi: tekrar bozulursa yeniden açılabilir
    else:
        tool["fail_streak"] = tool.get("fail_streak", 0) + 1
        tool["last_fail"] = tool["runs"][-1]["time"]
    save_json(path, data)
    return tool


def set_trial(slug: str, trial: dict, path=None) -> None:
    """Kullanıcı'nın agent denemesinin sonucunu yazar (çalıştırma sayacını etkilemez)."""
    path = path or USAGE_PATH
    data = load(path)
    data["tools"].setdefault(slug, {"runs": [], "fail_streak": 0})["trial"] = trial
    save_json(path, data)


def merged_tools() -> list[str]:
    return sorted(p.name for p in TOOLS_DIR.iterdir() if p.is_dir()) if TOOLS_DIR.exists() else []


def _trial_view(trial: dict) -> dict:
    """Konseyin göreceği deneme özeti: Kullanıcı'nın agent notu."""
    return {k: trial[k] for k in ("time", "status", "steps", "note") if k in trial}


def summary(path=None) -> list[dict]:
    """Konseyin göreceği kısa özet: her araç için son durum."""
    data = load(path)
    out = []
    for slug in merged_tools():
        t = data["tools"].get(slug)
        has_hook = (TOOLS_DIR / slug / "hook.json").exists()
        if not t or not t.get("runs"):
            out.append({
                "slug": slug, "never_ran": True,
                "note": "hiç çalıştırılmadı" + ("" if has_hook else " (hook.json yok, kendiliğinden çalışmıyor)"),
                **({"trial": _trial_view(t["trial"])} if t and t.get("trial") else {}),
            })
            continue
        runs = t["runs"]
        last = runs[-1]
        entry = {
            "slug": slug,
            "runs": len(runs),
            "ok_runs": sum(r["ok"] for r in runs),
            "last_run": last["time"],
            "last_ok": last["ok"],
            "last_seconds": last["seconds"],
            "fail_streak": t.get("fail_streak", 0),
            "last_output": last["output"][-200:],
        }
        if t.get("fail_streak", 0) >= BROKEN_STREAK:
            entry["broken"] = True
        if t.get("trial"):
            entry["trial"] = _trial_view(t["trial"])
        out.append(entry)
    return out


def reopen_broken(backlog, path=None) -> list[str]:
    """Bozuk araçların backlog işini (done ise) bir kez yeniden açar. Açılanları döndürür."""
    path = path or USAGE_PATH
    data = load(path)
    reopened = []
    for slug, t in data["tools"].items():
        if t.get("fail_streak", 0) < BROKEN_STREAK or t.get("reopened"):
            continue
        reason = (t["runs"][-1]["output"] if t.get("runs") else "")[-300:]
        if backlog.reopen(slug, f"Araç son {t['fail_streak']} çalıştırmada hata verdi. "
                                f"Hatayı bul ve düzelt, kapsamı büyütme. Son çıktı: {reason}"):
            t["reopened"] = log.now_iso()
            reopened.append(slug)
            log.write("tool_reopened", item=slug, fail_streak=t["fail_streak"])
    if reopened:
        save_json(path, data)
    return reopened
