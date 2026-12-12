"""Claude Code'u headless çalıştıran ince katman.

Kimlik: CLAUDE_CODE_OAUTH_TOKEN (abonelik, `claude setup-token`) veya ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import os
import shutil
import subprocess

from core import sandbox
from core.config import ROOT


def available() -> bool:
    has_auth = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")
    return bool(has_auth and shutil.which("claude"))


def run(
    prompt: str,
    model: str,
    max_turns: int,
    allowed_tools: str = "",
    timeout_minutes: int = 10,
) -> tuple[bool, str]:
    """Claude Code'a tek bir görev verir. (başarılı_mı, çıktı) döndürür.

    allowed_tools boşsa Claude sadece düşünüp cevap verir, dosyaya dokunamaz.
    """
    cmd = ["claude", "-p", prompt, "--model", model,
           "--max-turns", str(max_turns), "--output-format", "text"]
    if allowed_tools:
        cmd += ["--allowedTools", allowed_tools]
    try:
        # Claude Code sadece kendi kimliğini görür; NVIDIA, Resend ve GitHub anahtarları geçmez.
        auth = {k: os.environ[k] for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
                if os.environ.get(k)}
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout_minutes * 60,
            env=sandbox.safe_env(auth),
        )
    except subprocess.TimeoutExpired:
        return False, "Claude Code zaman aşımına uğradı."
    return proc.returncode == 0, (proc.stdout + proc.stderr)[-6000:]
