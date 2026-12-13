"""Hook'lar: merge edilmiş araçların döngüye kendiliğinden takılması.

Bir araç tools/<slug>/hook.json dosyasıyla hangi turdan sonra çalışacağını söyler:
  {"after": ["council", "build"], "run": ["python", "tools/<slug>/build.py"]}

Sadece main'e merge edilmiş (yani Mehmet'in onayından geçmiş) araçlar çalışır.
Hata veren bir hook döngüyü durdurmaz, sadece günlüğe yazılır.
"""

from __future__ import annotations

import json
import subprocess
import time

from core import log, sandbox, usage
from core.config import ROOT, TOOLS_DIR

HOOK_TIMEOUT_SECONDS = 120


def load_hooks(stage: str) -> list[tuple[str, list[str]]]:
    """Bu tur için tanımlı hook'lar: (araç, komut) listesi."""
    hooks = []
    for path in sorted(TOOLS_DIR.glob("*/hook.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.write("hook_invalid", tool=path.parent.name)
            continue
        cmd = spec.get("run")
        if stage in spec.get("after", []) and isinstance(cmd, list) and cmd:
            hooks.append((path.parent.name, [str(c) for c in cmd]))
    return hooks


def run_hooks(stage: str) -> list[str]:
    """Hook'ları çalıştırır. Başarılı olan araçların adlarını döndürür."""
    ok = []
    for tool, cmd in load_hooks(stage):
        start = time.monotonic()
        try:
            with sandbox.protect_state(f"hook:{tool}"):
                proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                      timeout=HOOK_TIMEOUT_SECONDS, env=sandbox.safe_env())
        except (subprocess.TimeoutExpired, OSError) as e:
            log.write("hook_failed", tool=tool, stage=stage, reason=str(e)[:200])
            usage.record(tool, stage, False, time.monotonic() - start, str(e))
            continue
        # Kayıt protect_state dışında: çekirdek yazar, araç dokunamaz.
        output = (proc.stdout + proc.stderr) if proc.returncode == 0 else (proc.stderr or proc.stdout)
        usage.record(tool, stage, proc.returncode == 0, time.monotonic() - start, output)
        if proc.returncode == 0:
            ok.append(tool)
        else:
            log.write("hook_failed", tool=tool, stage=stage,
                      reason=(proc.stderr or proc.stdout)[-300:])
    return ok
