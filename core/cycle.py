"""Yapım turu (Usta). Konseyin onayladığı en öncelikli işi yazar.

Adımlar:
  1. Bütçe: bugün yapım hakkı var mı, son yapımdan bu yana yeterli gün geçti mi?
  2. Seç: backlog'daki en öncelikli bekleyen iş (yoksa Claude hiç uyanmaz)
  3. Build (Claude Code) + aracın kendi testleri
  4. Guard: çekirdeğe veya kapsam dışına dokunulmadı mı?
  5. PR: araç ayrı dalda PR olarak açılır, sen merge edince sisteme girer
  6. Kayıt + mail (gift hattıysa "Bunu senin için yaptık")

Kullanım: python -m core.cycle [--dry-run] [--force] [--manual]
  --dry-run: Claude Code ve git/PR adımlarını çalıştırmaz.
  --force:   build_every_n_days beklemesini atlar (günlük limit yine geçerli).
  --manual:  elle başlatılan yapım. Kendi günlük sayacını (max_manual_builds_per_day)
             kullanır; otomatik yapımın hakkını ve iki günlük beklemesini harcamaz.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone

from core import apprentice, builder, guard, hooks, log, notify, thinker
from core.backlog import Backlog
from core.budget import Budget, BudgetExceeded
from core.config import load_config
from core.gitops import commit_state, git, push
from core.llm import NvidiaClient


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
    who = "Çırak" if item.get("built_by") == "cirak" else "Usta"
    git("commit", "-m", f"tool: {item['title']} ({who})")
    push("-u", "origin", branch)
    body = (
        f"**Yazan:** {who}\n\n**Hat:** {item.get('track', 'self')}\n\n**Neden:** {item.get('why', '')}\n\n"
        f"**Kapsam:**\n{item.get('spec', '')}\n\n"
        f"<details><summary>Test çıktısı</summary>\n\n```\n{test_output[-1500:]}\n```\n</details>\n\n"
        "Merge edersen araç Mycel'e katılır."
    )
    url = subprocess.run(
        ["gh", "pr", "create", "--title", f"[Mycel · {who}] {item['title']}",
         "--body", body, "--base", "main", "--head", branch],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    git("checkout", "main")
    return url


def rollback() -> None:
    """Başarısız denemenin dosyalarını geri alır (state/ hariç her şey)."""
    git("restore", "--source=HEAD", "--worktree", "--", ".", ":!state")
    git("clean", "-fd", "--", ".", ":!state")


def success_mail(item: dict, url: str) -> tuple[str, str]:
    track = item.get("track", "self")
    if track == "gift":
        return ("Bunu senin için yaptık: " + item["title"],
                f"{item.get('why', '')}\n\nMac'te kurulum adımları PR'daki README'de:\n{url}")
    if track == "money":
        return ("Para denemesi hazır: " + item["title"],
                f"{item.get('why', '')}\n\nBu bir MVP, hiçbir yere yayınlanmadı. "
                f"Yayın kararı senin.\n{url}")
    who = "Çırak (NVIDIA)" if item.get("built_by") == "cirak" else "Usta (Claude)"
    return ("Yeni araç: " + item["title"], f"Yazan: {who}\n\n{item.get('why', '')}\n\n{url}")


def skip(reason: str, dry_run: bool = False, **fields) -> int:
    """Yapımın neden atlandığını günlüğe yazar ve kaydı main'e işler (dry-run hariç).

    Önceden bu satırlar sadece runner'da kalıyordu; artık konsey ve panel de görür.
    """
    log.write("build_skipped", reason=reason, **fields)
    if not dry_run:
        try:
            commit_state(f"state: yapım atlandı ({reason[:40]})")
        except subprocess.CalledProcessError as e:
            print(f"[mycel] atlama kaydı yazılamadı: {(e.stderr or '')[-200:]}")
    return 0


def main(dry_run: bool = False, force: bool = False, manual: bool = False) -> int:
    cfg = load_config()
    budget = Budget(cfg["budget"])
    backlog = Backlog()

    if not manual and not force and not budget.build_due():
        return skip("build_every_n_days dolmadı", dry_run)
    item = backlog.next_pending()
    if not item:
        return skip("backlog boş", dry_run)
    try:
        budget.start("manual_build" if manual else "build")
    except BudgetExceeded as e:
        return skip(str(e), dry_run)

    if dry_run:
        log.write("build_skipped", item=item["slug"], reason="dry-run")
        notify.send("Yapım (dry-run)", f"Sıradaki iş: {item['title']} [{item.get('track')}]")
        return 0

    if not manual:
        budget.mark_build()
    if not item.get("plan"):
        try:
            tools = [{"slug": p.name} for p in sorted(builder.TOOLS_DIR.iterdir()) if p.is_dir()]
            plan = thinker.make_plan(NvidiaClient(cfg["nvidia"], budget), item, tools)
        except BudgetExceeded:
            plan = None
        if plan:
            item["plan"] = plan
            log.write("plan_made", item=item["slug"], model=plan.get("model"))
    item["attempts"] += 1
    log.write("build_started", item=item["slug"], track=item.get("track"), attempt=item["attempts"])
    ok, tests_ok, test_out, claude_out = False, False, "", ""

    # 1) Çırak (NVIDIA) önce dener. Gift ve money hatları doğrudan Usta'ya gider.
    if item.get("track", "self") in cfg["apprentice"]["tracks"]:
        tests_ok, test_out = apprentice.run(item, cfg, budget)
        if tests_ok:
            # Çırak testlerini kendisi yazdı: PR'dan önce Şüpheci inceler.
            passed, reason = apprentice.review(item, cfg, budget)
            if not passed:
                tests_ok = False
                test_out = f"Testler geçti ama Şüpheci incelemesi reddetti: {reason}"
        ok = tests_ok
        if tests_ok:
            item["built_by"] = "cirak"
        else:
            item["apprentice_error"] = test_out[-1500:]
            log.write("apprentice_handoff", item=item["slug"], reason=test_out[-200:])

    # 2) Çırak başaramadıysa (ya da hattı dışındaysa) Usta (Claude) devralır.
    if not tests_ok:
        ok, claude_out = builder.run_builder(item, cfg)
        tests_ok, test_out = builder.run_tests(item["slug"]) if ok else (False, "")
        item["built_by"] = "usta"

    files = guard.changed_files("HEAD")
    bad = guard.violations(files, cfg["protected_paths"]) + out_of_scope(files, item["slug"])

    if ok and tests_ok and not bad:
        try:
            url = open_pr(item, test_out)
            item["status"], item["pr"] = "in_review", url
            log.write("pr_opened", item=item["slug"], url=url, built_by=item["built_by"])
            subject, text = success_mail(item, url)
        except subprocess.CalledProcessError as e:
            log.write("pr_failed", item=item["slug"], reason=(e.stderr or "")[-300:])
            subject, text = "PR açılamadı", item["slug"]
    else:
        reason = (
            "korunan/kapsam dışı dosyalar: " + ", ".join(sorted(set(bad))) if bad
            else "testler geçmedi" if ok else "Claude Code başarısız"
        )
        rollback()
        if item["attempts"] >= cfg["budget"]["max_build_attempts_per_item"]:
            item["status"] = "blocked"
        log.write("build_failed", item=item["slug"], reason=reason,
                  detail=(test_out or claude_out)[-500:], status=item["status"])
        subject, text = f"Yapım başarısız: {item['slug']}", f"{reason}\nDurum: {item['status']}"

    backlog.save()
    hooks.run_hooks("build")
    commit_state(f"state: yapım {item['slug']}")
    notify.send(subject, text)
    return 0


if __name__ == "__main__":
    sys.exit(main(dry_run="--dry-run" in sys.argv, force="--force" in sys.argv,
                  manual="--manual" in sys.argv))
