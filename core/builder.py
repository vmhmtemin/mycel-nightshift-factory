"""Builder (Usta): Claude Code'a backlog'daki bir aracı yazdırır ve testlerini çalıştırır."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core import claude, sandbox, thinker
from core.config import PROMPTS_DIR, ROOT, TOOLS_DIR

# Builder'ın kullanabileceği araçlar. Git, ağ ve rastgele komutlar yok.
ALLOWED_TOOLS = ",".join([
    "Read", "Write", "Edit", "Glob", "Grep",
    "Bash(python -m pytest:*)", "Bash(python:*)", "Bash(ls:*)", "Bash(node --test:*)",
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
    """Aracın kendi testlerini çalıştırır: Python (test_*.py) ve/veya JavaScript (*.test.mjs).

    Test yoksa başarısız sayılır. Python testleri ağ bekçisiyle, JavaScript testleri internetsiz
    Docker kutusunda çalışır (kutu yoksa doğrudan node ile).
    """
    tests = TOOLS_DIR / slug / "tests"
    py = tests.exists() and any(tests.glob("test_*.py"))
    js = tests.exists() and any(tests.glob("*.test.mjs"))
    if not (py or js):
        return False, f"tools/{slug}/tests altında test yok (test_*.py ya da *.test.mjs)."
    ok, out = True, ""
    with sandbox.protect_state(f"tests:{slug}"):
        runs = ([(["python", "-m", "pytest", str(tests), "-q", "-p", "no:cacheprovider"], ROOT)]
                if py else []) + ([node_test_cmd(slug)] if js else [])
        for cmd, cwd in runs:
            try:
                proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600,
                                      env=sandbox.safe_env(net_allow=[]))  # testler her zaman ağsız
            except (subprocess.TimeoutExpired, FileNotFoundError) as e:
                return False, f"Testler çalıştırılamadı: {type(e).__name__}"
            ok = ok and proc.returncode == 0
            out += (proc.stdout + proc.stderr)[-1500:]
    return ok, out[-3000:]


def node_test_cmd(slug: str) -> tuple[list[str], Path]:
    """JavaScript testleri: mümkünse internetsiz Docker kutusunda, değilse doğrudan node.

    `node --test` argümansız çalışınca bulunduğu klasörde *.test.mjs dosyalarını kendisi bulur
    (Node 18 ve 22'de aynı davranış). (komut, çalışma klasörü) döndürür.
    """
    import shutil
    image = "mycel-agent:latest"
    if shutil.which("docker") and subprocess.run(
            ["docker", "image", "inspect", image], capture_output=True).returncode == 0:
        tool = (TOOLS_DIR / slug).resolve()
        return (["docker", "run", "--rm", "--network", "none", "--memory", "512m",
                 "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                 "-v", f"{tool}:/t:ro", "-w", "/t", image, "node", "--test"], ROOT)
    return ["node", "--test"], TOOLS_DIR / slug
