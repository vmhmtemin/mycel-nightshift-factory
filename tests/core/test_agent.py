"""Mycel çekirdek testleri: agent döngüsü ve deneme turu."""

import pytest

from core import log
from core.budget import Budget, BudgetExceeded
from core.config import load_config

def test_agent_budget_is_daily_and_separate(tmp_path):
    b = Budget({"max_agent_requests_per_day": 2, "nvidia_max_requests_per_run": 16}, tmp_path / "b.json")
    b.spend_agent(); b.spend_agent()
    with pytest.raises(BudgetExceeded):
        b.spend_agent()
    assert b.nvidia_requests == 0  # konseyin payı etkilenmez
    again = Budget({"max_agent_requests_per_day": 2}, tmp_path / "b.json")
    assert again.agent_left() == 0  # aynı gün yeni çalıştırmada da sayılır


def test_agent_docker_is_locked_down(tmp_path):
    from core import agent
    from core.config import ROOT
    args = agent.docker_args({"deps_dir": str(tmp_path / "yok")}, None)
    assert ["--network", "none"] == args[args.index("--network"):args.index("--network") + 2]
    assert f"{ROOT}:/repo:ro" in args
    assert not any(a.endswith(":rw") for a in args)
    env = agent.container_env()
    assert not any("KEY" in k or "TOKEN" in k for k in env)


def test_agent_writes_only_own_tool_folder(tmp_path, monkeypatch):
    from core import agent
    monkeypatch.setattr(agent, "ROOT", tmp_path)
    args = agent.docker_args({"deps_dir": "/yok"}, tmp_path / "tools" / "aracim")
    assert f"{(tmp_path / 'tools' / 'aracim').resolve()}:/repo/tools/aracim:rw" in args
    for bad in (tmp_path / "core", tmp_path / "tools", tmp_path / "tools" / "a" / "b"):
        with pytest.raises(ValueError):
            agent.docker_args({"deps_dir": "/yok"}, bad)
    with pytest.raises(ValueError):
        agent.docker_args({"deps_dir": "/yok"}, tmp_path.parent / "disari")


def test_agent_templates_use_our_finish_line():
    pytest.importorskip("minisweagent")
    from core import agent
    conf = agent.templates()
    assert "mode" not in conf["agent"]
    assert f"echo {agent.FINISH} &&" in conf["agent"]["instance_template"]


def test_trial_round_records_notes_and_skips_unchanged(tmp_path, monkeypatch):
    from core import trial, usage
    tools = tmp_path / "tools"
    for slug in ("a", "b", "c"):
        (tools / slug).mkdir(parents=True)
        (tools / slug / "main.py").write_text(f"print('{slug}')")
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    monkeypatch.setattr(trial, "TOOLS_DIR", tools)
    calls = []

    def fake(task, cfg, budget, step_limit):
        calls.append(task)
        return {"status": "Submitted", "note": "ÇALIŞIYOR\ntestler geçti", "steps": 5, "seconds": 3.0,
                "commands": []}

    cfg = {"agent": {"trials_per_council": 2, "trial_steps": 4}}
    b = Budget({"max_agent_requests_per_day": 100}, tmp_path / "b.json")
    first = trial.run_trials(cfg, b, runner=fake)
    assert [r["slug"] for r in first] == ["a", "b"]
    assert "tools/a" in calls[0]
    second = trial.run_trials(cfg, b, runner=fake)
    assert [r["slug"] for r in second] == ["c"]  # a ve b değişmedi
    (tools / "a" / "main.py").write_text("print('yeni')")
    assert [r["slug"] for r in trial.run_trials(cfg, b, runner=fake)] == ["a"]
    view = {e["slug"]: e for e in usage.summary()}
    assert view["a"]["trial"]["note"].startswith("ÇALIŞIYOR")
    assert "hash" not in view["a"]["trial"]


def test_trial_round_respects_agent_budget(tmp_path, monkeypatch):
    from core import trial, usage
    tools = tmp_path / "tools"; (tools / "a").mkdir(parents=True)
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    monkeypatch.setattr(trial, "TOOLS_DIR", tools)
    b = Budget({"max_agent_requests_per_day": 3}, tmp_path / "b.json")
    out = trial.run_trials({"agent": {"trial_steps": 12}}, b, runner=lambda *a, **k: 1 / 0)
    assert out == []
    assert log.tail(1)[0]["event"] == "trial_skipped"


def test_trial_round_skips_when_agent_unavailable(tmp_path, monkeypatch):
    from core import trial
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    cfg = load_config()
    assert trial.run_trials(cfg, Budget(cfg["budget"], tmp_path / "b.json")) == []
    assert log.tail(1)[0]["event"] == "trial_skipped"
