"""Mycel'in bir döngüsü. GitHub Actions bunu günde bir kez çalıştırır.

Adımlar:
  1. Bütçe kontrolü
  2. Reflect  (NVIDIA)      : günlüğe bakıp yeni araç fikirleri üretir
  3. Seç                     : backlog'dan en öncelikli işi alır
  4. Build    (Claude Code)  : aracı yazar ve testlerini çalıştırır
  5. Guard                   : çekirdeğe ve kapsam dışına dokunulmadığını doğrular
  6. PR                      : aracı ayrı bir dalda PR olarak açar (sen merge edersin)
  7. Kayıt + mail

Kullanım: python -m core.cycle [--dry-run]
  --dry-run: Claude Code ve git/PR adımlarını çalıştırmaz (yerel deneme için).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from core import builder, guard, log, notify
from core.backlog import Backlog
from core.budget import Budget, BudgetExceeded
from core.config import PROMPTS_DIR, load_config
from core.llm import NvidiaClient, extract_json


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def reflect(nvidia: NvidiaClient, backlog: Backlog, window: int) -> list[str]:
    """Günlüğe bakarak yeni fikirleri backlog'a ekler. Eklenen slug'ları döndürür."""
    if not nvidia.available:
        log.write("reflect_skipped", reason="NVIDIA_API_KEY yok")
        return []
    user = json.dumps(
        {"log": log.tail(window), "backlog": [
            {k: i[k] for k in ("slug", "title", "status")} for i in backlog.items
        ]},
        ensure_ascii=False,
    )
    try:
        ideas = extract_json(nvidia.chat((PROMPTS_DIR / "reflect.md").read_text(), user))
    except Exception as e:
        log.write("reflect_failed", reason=str(e)[:300])
        return []
    added = []
    for idea in ideas[:2] if isinstance(ideas, list) else []:
        if isinstance(idea, dict) and backlog.add(idea):
            added.append(backlog.items[-1]["slug"])
    log.write("reflect_done", added=added)
    return added


def out_of_scope(files: list[str], slug: str) -> list[str]:
    """Builder sadece kendi araç klasörüne (ve docs/) yazabilir. Durum dosyaları hariç."""
    allowed = (f"tools/{slug}/", "docs/", "state/")
    return [f for f in files if not f.startswith(allowed)]


def open_pr(item: dict, test_output: str) -> str:
    """Değişiklikleri yeni bir dala commit'leyip PR açar. PR linkini döndürür."""
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    branch = f"mycel/{item['slug']}-{date}"
    git("checkout", "-b", branch)
    git("add", f"tools/{item['slug']}")
    if os.path.isdir("docs"):
        git("add", "docs")
    git("commit", "-m", f"tool: {item['title']}")
    git("push", "-u", "origin", branch)
    body = (
        f"**Neden:** {item.get('why', '')}\n\n**Kapsam:**\n{item.get('spec', '')}\n\n"
        f"<details><summary>Test çıktısı</summary>\n\n```\n{test_output[-1500:]}\n```\n</details>\n\n"
        "Merge edersen araç Mycel'e katılır."
    )
    url = subprocess.run(
        ["gh", "pr", "create", "--title", f"[Mycel] {item['title']}",
         "--body", body, "--base", "main", "--head", branch],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    git("checkout", "main")
    return url


def commit_state(message: str) -> None:
    """state/ değişikliklerini (günlük, backlog, bütçe) main'e yazar."""
    git("add", "state")
    if git("status", "--porcelain", "state"):
        git("commit", "-m", message)
        git("push", "origin", "main")


def main(dry_run: bool = False) -> int:
    cfg = load_config()
    budget = Budget(cfg["budget"])
    backlog = Backlog()

    try:
        budget.start_cycle()
    except BudgetExceeded as e:
        log.write("cycle_skipped", reason=str(e))
        return 0

    log.write("cycle_started", dry_run=dry_run)
    summary: list[str] = []

    # 2. Reflect
    added = reflect(NvidiaClient(cfg["nvidia"], budget), backlog, cfg["reflect_log_window"])
    if added:
        summary.append("Yeni fikirler: " + ", ".join(added))

    # 3. Seç
    item = backlog.next_pending()
    if not item:
        log.write("idle", reason="backlog boş")
        summary.append("Backlog boş, yapılacak iş yok.")
    elif dry_run:
        log.write("build_skipped", item=item["slug"], reason="dry-run")
        summary.append(f"Sıradaki iş: {item['slug']} (dry-run, yazılmadı)")
    else:
        # 4. Build
        item["attempts"] += 1
        log.write("build_started", item=item["slug"], attempt=item["attempts"])
        ok, claude_out = builder.run_claude(item, cfg["budget"])
        tests_ok, test_out = builder.run_tests(item["slug"]) if ok else (False, "")

        # 5. Guard
        files = guard.changed_files("HEAD")
        bad = guard.violations(files, cfg["protected_paths"]) + out_of_scope(files, item["slug"])

        if ok and tests_ok and not bad:
            # 6. PR
            try:
                url = open_pr(item, test_out)
                item["status"] = "in_review"
                item["pr"] = url
                log.write("pr_opened", item=item["slug"], url=url)
                summary.append(f"PR açıldı: {item['title']}\n{url}")
            except subprocess.CalledProcessError as e:
                log.write("pr_failed", item=item["slug"], reason=(e.stderr or "")[-300:])
                summary.append(f"PR açılamadı: {item['slug']}")
        else:
            reason = (
                "korunan/kapsam dışı dosyalar: " + ", ".join(bad) if bad
                else "testler geçmedi" if ok else "Claude Code başarısız"
            )
            # Başarısız denemenin dosyalarını geri al (state/ hariç her şey).
            git("restore", "--source=HEAD", "--worktree", "--", ".", ":!state")
            git("clean", "-fd", "--", ".", ":!state")
            if item["attempts"] >= cfg["budget"]["max_build_attempts_per_item"]:
                item["status"] = "blocked"
            log.write("build_failed", item=item["slug"], reason=reason,
                      detail=(test_out or claude_out)[-500:], status=item["status"])
            summary.append(f"Başarısız: {item['slug']} ({reason}). Durum: {item['status']}")

    backlog.save()
    log.write("cycle_finished")

    if not dry_run:
        commit_state("state: döngü kaydı")
    notify.send(
        "Döngü raporu",
        "\n\n".join(summary) + "\n\nBütçe: "
        f"bugün {budget.state['cycles']}/{cfg['budget']['max_cycles_per_day']} döngü, "
        f"{budget.nvidia_requests} NVIDIA isteği.",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(dry_run="--dry-run" in sys.argv))
