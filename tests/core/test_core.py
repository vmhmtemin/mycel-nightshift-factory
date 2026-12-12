"""Çekirdek testleri: guard, bütçe, backlog ve log."""

import json

import pytest

from core import log
from core.backlog import Backlog, slugify
from core.budget import Budget, BudgetExceeded
from core.config import load_config
from core.cycle import out_of_scope
from core.guard import violations
from core.llm import extract_json

PROTECTED = load_config()["protected_paths"]


def test_guard_blocks_core_changes():
    files = ["tools/x/a.py", "core/cycle.py", ".github/workflows/cycle.yml", "CLAUDE.md"]
    assert violations(files, PROTECTED) == files[1:]


def test_guard_allows_tools():
    assert violations(["tools/log-panel/build.py", "docs/index.html"], PROTECTED) == []


def test_scope_only_own_tool():
    files = ["tools/a/x.py", "tools/b/y.py", "docs/index.html", "state/log.jsonl", "README.md"]
    assert out_of_scope(files, "a") == ["tools/b/y.py", "README.md"]


def test_budget_daily_limit(tmp_path):
    limits = {"max_cycles_per_day": 1, "nvidia_max_requests_per_cycle": 2}
    b = Budget(limits, tmp_path / "budget.json")
    b.start_cycle()
    with pytest.raises(BudgetExceeded):
        Budget(limits, tmp_path / "budget.json").start_cycle()


def test_budget_nvidia_limit(tmp_path):
    b = Budget({"max_cycles_per_day": 1, "nvidia_max_requests_per_cycle": 2}, tmp_path / "b.json")
    b.spend_nvidia()
    b.spend_nvidia()
    with pytest.raises(BudgetExceeded):
        b.spend_nvidia()


def test_backlog_dedupe_and_priority(tmp_path):
    bl = Backlog(tmp_path / "backlog.json")
    assert bl.add({"title": "Hata Özeti", "priority": 2})
    assert not bl.add({"slug": "hata-ozeti"})
    assert bl.add({"title": "Panel", "priority": 5})
    assert bl.next_pending()["slug"] == "panel"


def test_slugify_turkish():
    assert slugify("Çok Güzel Şey!") == "cok-guzel-sey"


def test_log_write_and_tail(tmp_path):
    path = tmp_path / "log.jsonl"
    log.write("a", path=path, x=1)
    log.write("b", path=path)
    assert [e["event"] for e in log.tail(5, path)] == ["a", "b"]
    assert json.loads(path.read_text().splitlines()[0])["x"] == 1


def test_extract_json_from_chatty_reply():
    assert extract_json('Tabii! [{"slug": "a"}] umarım işe yarar') == [{"slug": "a"}]
    assert extract_json("[]") == []
