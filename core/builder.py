"""Builder (Usta): Claude Code'a backlog'daki bir aracı yazdırır ve testlerini çalıştırır."""

from __future__ import annotations

import subprocess

from core import claude, sandbox, thinker
from core.config import PROMPTS_DIR, ROOT, TOOLS_DIR

# Builder'ın kullanabileceği araçlar. Git, ağ ve rastgele komutlar yok.
ALLOWED_TOOLS = ",".join([
    "Read", "Write", "Edit", "Glob", "Grep",
    "Bash(python -m pytest:*)", "Bash(python:*)", "Bash(ls:*)",
])


def build_prompt(item: dict, tracks: dict) -> str:
    template = (PROMPTS_DIR / "build.md").read_text(encoding="utf-8")
    track = item.get("track", "self")
    extra = (PROMPTS_DIR / f"track_{track}.md")
    return (
        template.replace("{{slug}}", item["slug"])
        .replace("{{title}}", item["title"])
        .replace("{{why}}", item.get("why", ""))
        .replace("{{spec}}", item.get("spec", ""))
        .replace("{{track}}", f"{track}: {tracks.get(track, '')}")
        .replace("{{plan}}", thinker.format_plan(item.get("plan")))
        .replace("{{apprentice}}", apprentice_note(item))
        .replace("{{track_rules}}", extra.read_text(encoding="utf-8") if extra.exists() else "")
    )


def apprentice_note(item: dict) -> str:
    """Çırak denediyse Usta'ya devredilen taslak ve hata bilgisi."""
    err = item.get("apprentice_error")
    if not err:
        return ""
    return ("Çırak bu işi denedi ama testler geçmedi. Taslağı tools/" + item["slug"] +
            "/ altında duruyor: önce onu oku, işe yarayanı koru, hatayı düzelt.\n"
            "Son test çıktısı:\n" + err)


def run_builder(item: dict, cfg: dict) -> tuple[bool, str]:
    c = cfg["claude"]
    with sandbox.protect_state(f"usta:{item['slug']}"):
        return claude.run(
            build_prompt(item, cfg["tracks"]),
            model=c["builder_model"],
            max_turns=c["builder_max_turns"],
            allowed_tools=ALLOWED_TOOLS,
            timeout_minutes=c["builder_timeout_minutes"],
        )


def run_tests(slug: str) -> tuple[bool, str]:
    """Aracın kendi testlerini çalıştırır. Test yoksa başarısız sayılır."""
    tests = TOOLS_DIR / slug / "tests"
    if not tests.exists() or not any(tests.glob("test_*.py")):
        return False, f"tools/{slug}/tests altında test yok."
    with sandbox.protect_state(f"tests:{slug}"):
        try:
            proc = subprocess.run(
                ["python", "-m", "pytest", str(tests), "-q", "-p", "no:cacheprovider"],
                cwd=ROOT, capture_output=True, text=True, timeout=600,
                env=sandbox.safe_env(net_allow=[]),  # testler her zaman ağsız
            )
        except subprocess.TimeoutExpired:
            return False, "Testler 10 dakikada bitmedi."
    return proc.returncode == 0, (proc.stdout + proc.stderr)[-3000:]
