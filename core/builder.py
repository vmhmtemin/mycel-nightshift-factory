"""Builder: Claude Code'u headless çalıştırıp backlog'daki bir aracı yazdırır.

Claude Code'un kimlik bilgisi CLAUDE_CODE_OAUTH_TOKEN (abonelik, `claude setup-token`
ile alınır) ya da ANTHROPIC_API_KEY ortam değişkeninden gelir.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.config import PROMPTS_DIR, ROOT, TOOLS_DIR

# Builder'ın kullanabileceği araçlar. Ağ erişimi, git ve rastgele komutlar yok.
ALLOWED_TOOLS = ",".join([
    "Read", "Write", "Edit", "Glob", "Grep",
    "Bash(python -m pytest:*)", "Bash(python:*)", "Bash(ls:*)",
])


def build_prompt(item: dict) -> str:
    template = (PROMPTS_DIR / "build.md").read_text(encoding="utf-8")
    return (
        template.replace("{{slug}}", item["slug"])
        .replace("{{title}}", item["title"])
        .replace("{{why}}", item.get("why", ""))
        .replace("{{spec}}", item.get("spec", ""))
    )


def run_claude(item: dict, budget_cfg: dict) -> tuple[bool, str]:
    """Claude Code'u çalıştırır. (başarılı_mı, çıktı) döndürür."""
    cmd = [
        "claude", "-p", build_prompt(item),
        "--max-turns", str(budget_cfg["claude_max_turns"]),
        "--allowedTools", ALLOWED_TOOLS,
        "--output-format", "text",
    ]
    try:
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True,
            timeout=budget_cfg["claude_timeout_minutes"] * 60,
        )
    except subprocess.TimeoutExpired:
        return False, "Claude Code zaman aşımına uğradı."
    return proc.returncode == 0, (proc.stdout + proc.stderr)[-4000:]


def run_tests(slug: str) -> tuple[bool, str]:
    """Aracın kendi testlerini çalıştırır. Test yoksa başarısız sayılır."""
    tests = TOOLS_DIR / slug / "tests"
    if not tests.exists() or not any(tests.glob("test_*.py")):
        return False, f"tools/{slug}/tests altında test yok."
    proc = subprocess.run(
        ["python", "-m", "pytest", str(tests), "-q"],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr)[-3000:]
