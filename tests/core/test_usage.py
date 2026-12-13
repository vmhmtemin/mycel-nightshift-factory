"""Mycel çekirdek testleri: kullanım kaydı."""

import pytest

from core import log
from core.backlog import Backlog
from core.budget import Budget, BudgetExceeded
from core.config import load_config

def test_hook_runs_are_recorded_in_usage(tmp_path, monkeypatch):
    from core import hooks, usage
    tools = tmp_path / "tools"; tools.mkdir()
    good = tools / "a"; good.mkdir()
    (good / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "print(42)"]}')
    bad = tools / "b"; bad.mkdir()
    (bad / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "raise SystemExit(3)"]}')
    (tools / "c").mkdir()  # hook'suz araç
    monkeypatch.setattr(hooks, "TOOLS_DIR", tools)
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    hooks.run_hooks("council")
    data = usage.load()
    assert data["tools"]["a"]["runs"][-1]["ok"] is True
    assert "42" in data["tools"]["a"]["runs"][-1]["output"]
    assert data["tools"]["b"]["fail_streak"] == 1
    by_slug = {e["slug"]: e for e in usage.summary()}
    assert by_slug["a"]["last_ok"] is True
    assert by_slug["b"]["last_ok"] is False
    assert by_slug["c"]["never_ran"] is True and "hook.json yok" in by_slug["c"]["note"]


def test_usage_keeps_last_runs_only():
    from core import usage
    for i in range(usage.KEEP_RUNS + 5):
        usage.record("x", "council", True, 0.1, "o" * 2000)
    t = usage.load()["tools"]["x"]
    assert len(t["runs"]) == usage.KEEP_RUNS
    assert len(t["runs"][-1]["output"]) == usage.OUTPUT_TAIL


def test_broken_tool_reopened_once(tmp_path):
    from core import usage
    b = Backlog(tmp_path / "backlog.json")
    b.add({"slug": "aracim", "title": "Aracım", "spec": "eski"})
    b.get("aracim").update(status="done", pr=7, built_by="usta")
    for _ in range(usage.BROKEN_STREAK):
        usage.record("aracim", "council", False, 1.0, "Traceback: boom")
    assert usage.reopen_broken(b) == ["aracim"]
    item = b.get("aracim")
    assert item["status"] == "pending" and item["attempts"] == 0
    assert "boom" in item["spec"] and "pr" not in item
    assert usage.reopen_broken(b) == []  # ikinci kez açılmaz
    assert "tool_reopened" in [e["event"] for e in log.tail(3)]
    usage.record("aracim", "council", True, 1.0)  # düzeldi
    assert usage.load()["tools"]["aracim"]["fail_streak"] == 0
    assert "reopened" not in usage.load()["tools"]["aracim"]


def test_reopen_only_done_items(tmp_path):
    b = Backlog(tmp_path / "backlog.json")
    b.add({"slug": "bekleyen", "title": "Bekleyen"})
    assert b.reopen("bekleyen", "x") is False
    assert b.reopen("yok", "x") is False


def test_usage_file_is_protected():
    from core import sandbox
    assert any(p.name == "usage.json" for p in sandbox.protected_files())
