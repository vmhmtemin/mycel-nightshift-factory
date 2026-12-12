"""Çırak: işi önce NVIDIA'daki bir kod modeliyle yazmayı dener. Claude kotası harcamaz.

Döngü: yaz -> testleri çalıştır -> hata varsa hatayı göster ve düzelttir (en fazla N tur).
Testler geçerse iş Çırak'ındır; geçmezse taslak yerinde bırakılır ve Usta devralır.
Çırak sadece tools/<slug>/ altına yazabilir; başka yola yazma girişimi yok sayılır.
"""

from __future__ import annotations

import json
from pathlib import Path

from core import builder, log, thinker
from core.budget import BudgetExceeded
from core.config import PROMPTS_DIR, ROOT, TOOLS_DIR
from core.llm import NvidiaClient, extract_json

MAX_FILE_BYTES = 60_000


def coder_client(cfg: dict, budget) -> NvidiaClient:
    """Konseyden ayrı, kod için güçlü modeli tercih eden NVIDIA istemcisi."""
    nv = cfg["nvidia"]
    c = {**nv, "prefer": cfg["apprentice"]["prefer"],
         "max_tokens": cfg["apprentice"]["max_tokens"], "temperature": 0.2}
    return NvidiaClient(c, budget)


def safe_path(slug: str, rel: str) -> Path | None:
    """Yazılacak yol tools/<slug>/ içinde mi? Değilse None."""
    base = (TOOLS_DIR / slug).resolve()
    target = (ROOT / rel).resolve()
    if target == base or base not in target.parents:
        return None
    return target


def current_files(slug: str) -> dict[str, str]:
    """Aracın şu anki dosyaları (önceki denemenin taslağı)."""
    base = TOOLS_DIR / slug
    out = {}
    for p in sorted(base.rglob("*")) if base.exists() else []:
        if p.is_file() and "__pycache__" not in p.parts and p.stat().st_size < MAX_FILE_BYTES:
            out[str(p.relative_to(ROOT))] = p.read_text(encoding="utf-8", errors="replace")
    return out


def write_files(slug: str, files: list) -> list[str]:
    """Modelin döndürdüğü dosyaları yazar. Yazılanların yollarını döndürür."""
    written = []
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get("content"), str):
            continue
        target = safe_path(slug, str(f.get("path", "")))
        if target is None or len(f["content"]) > MAX_FILE_BYTES:
            log.write("apprentice_path_rejected", item=slug, file=str(f.get("path"))[:120])
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f["content"], encoding="utf-8")
        written.append(str(target.relative_to(ROOT)))
    return written


def run(item: dict, cfg: dict, budget) -> tuple[bool, str]:
    """Çırak denemesi. (testler_geçti_mi, son test çıktısı) döndürür."""
    nvidia = coder_client(cfg, budget)
    if not nvidia.available:
        return False, "NVIDIA_API_KEY yok"
    system = (PROMPTS_DIR / "cirak.md").read_text(encoding="utf-8").replace("{{slug}}", item["slug"])
    last_error = ""
    for attempt in range(1, cfg["apprentice"]["max_rounds"] + 1):
        user = json.dumps({
            "item": {k: item.get(k) for k in ("slug", "title", "track", "why", "spec")},
            "plan": thinker.format_plan(item.get("plan")),
            "current_files": current_files(item["slug"]),
            "previous_test_output": last_error[-2500:],
        }, ensure_ascii=False)
        try:
            data = extract_json(nvidia.chat(system, user))
        except BudgetExceeded:
            break
        except Exception as e:
            last_error = f"Cevap okunamadı: {str(e)[:200]}"
            continue
        written = write_files(item["slug"], data.get("files", []) if isinstance(data, dict) else [])
        ok, out = builder.run_tests(item["slug"])
        log.write("apprentice_round", item=item["slug"], round=attempt,
                  files=len(written), tests_ok=ok, model=getattr(nvidia, "_model", None))
        if ok:
            return True, out
        last_error = out
    return False, last_error


def review(item: dict, cfg: dict, budget) -> tuple[bool, str]:
    """Şüpheci, Çırak'ın kodunu ve testlerini plana karşı inceler. (geçti_mi, gerekçe).

    İnceleme yapılamazsa (anahtar yok, bütçe bitti, cevap okunamadı) güvenli tarafta kalıp
    işi Usta'ya devreder.
    """
    nvidia = NvidiaClient(cfg["nvidia"], budget)
    if not nvidia.available:
        return False, "inceleme yapılamadı (NVIDIA_API_KEY yok)"
    prompt = (PROMPTS_DIR / "roles" / "supheci_review.md").read_text(encoding="utf-8")
    user = json.dumps({
        "item": {k: item.get(k) for k in ("slug", "title", "track", "why", "spec")},
        "plan": thinker.format_plan(item.get("plan")),
        "files": current_files(item["slug"]),
    }, ensure_ascii=False)
    for _ in range(2):
        try:
            data = extract_json(nvidia.chat(prompt, user))
        except BudgetExceeded:
            break
        except Exception:
            continue
        if isinstance(data, dict) and data.get("verdict") in ("ok", "weak"):
            reason = str(data.get("reason", ""))[:400]
            log.write("apprentice_review", item=item["slug"], verdict=data["verdict"],
                      reason=reason, model=getattr(nvidia, "_model", None))
            return data["verdict"] == "ok", reason
    return False, "inceleme yapılamadı"
