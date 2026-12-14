"""Hook'lar: merge edilmiş araçların döngüye kendiliğinden takılması.

Bir araç tools/<slug>/hook.json dosyasıyla hangi turdan sonra çalışacağını söyler:
  {"after": ["council", "build"], "run": ["python", "tools/<slug>/build.py"]}

Ağ: hook'lar varsayılan olarak ağsız çalışır (core/netguard). Bir araç hook.json'a
"network": ["api.github.com"] yazarak adres isteyebilir; izin ancak config/mycel.json'daki
"hook_network" listesinde o araç için varsa verilir. Bağlantı her zaman anonimdir (anahtar yok).

Sadece main'e merge edilmiş (yani Mehmet'in onayından geçmiş) araçlar çalışır.
Hata veren bir hook döngüyü durdurmaz, sadece günlüğe yazılır.
"""

from __future__ import annotations

import json
import subprocess
import time

from core import log, sandbox, usage
from core.config import ROOT, TOOLS_DIR, load_config

HOOK_TIMEOUT_SECONDS = 120


def load_hooks(stage: str) -> list[tuple[str, list[str], list[str]]]:
    """Bu tur için tanımlı hook'lar: (araç, komut, istenen ağ adresleri) listesi."""
    hooks = []
    for path in sorted(TOOLS_DIR.glob("*/hook.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.write("hook_invalid", tool=path.parent.name)
            continue
        cmd = spec.get("run")
        if isinstance(cmd, list) and cmd and str(cmd[0]) not in ("python", "python3"):
            # Ağ bekçisi Python içinde çalışır; başka bir program (curl, bash) onu atlatabilir.
            log.write("hook_invalid", tool=path.parent.name, reason="hook sadece python ile çalışabilir")
            continue
        if stage in spec.get("after", []) and isinstance(cmd, list) and cmd:
            net = spec.get("network") if isinstance(spec.get("network"), list) else []
            hooks.append((path.parent.name, [str(c) for c in cmd], net))
    return hooks


def run_hooks(stage: str) -> list[str]:
    """Hook'ları çalıştırır. Başarılı olan araçların adlarını döndürür."""
    ok = []
    cfg = load_config()
    for tool, cmd, wanted_net in load_hooks(stage):
        allow = sandbox.network_grant(cfg, tool, wanted_net)
        start = time.monotonic()
        try:
            with sandbox.protect_state(f"hook:{tool}"):
                proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                      timeout=HOOK_TIMEOUT_SECONDS,
                                      env=sandbox.safe_env(net_allow=allow))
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
