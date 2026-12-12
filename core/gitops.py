"""Git ve GitHub (gh) yardımcıları."""

from __future__ import annotations

import base64
import json
import os
import subprocess


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def push(*args: str) -> str:
    """Push'u token'ı diske yazmadan yapar (checkout persist-credentials: false).

    Token sadece bu komutun argümanında yaşar; agent kodunun okuyabileceği .git/config'e girmez.
    """
    token = os.environ.get("GH_TOKEN", "")
    if not token:
        return git("push", *args)
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return git("-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic}",
               "push", *args)


def commit_state(message: str) -> None:
    """state/ ve docs/ (panel) değişikliklerini main'e yazar. Araya başka commit girdiyse rebase eder."""
    git("add", "state", "docs")
    if not git("status", "--porcelain", "state", "docs"):
        return
    git("commit", "-m", message)
    git("pull", "--rebase", "origin", "main")
    push("origin", "main")


def gh_json(*args: str):
    """gh komutunu çalıştırır ve JSON çıktısını döndürür. Hata olursa None."""
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"[mycel] gh hatası: {proc.stderr.strip()[:300]}")
        return None
    return json.loads(proc.stdout or "null")


def gh(*args: str) -> bool:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"[mycel] gh hatası: {proc.stderr.strip()[:300]}")
    return proc.returncode == 0
