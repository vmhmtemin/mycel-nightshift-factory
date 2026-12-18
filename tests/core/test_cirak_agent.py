"""Mycel çekirdek testleri: Çırak agent kipi."""

from core import log
from core.budget import Budget
from core.config import load_config

def _agent_cfg(steps=5):
    cfg = load_config()
    cfg["apprentice"]["mode"] = "agent"
    cfg["apprentice"]["agent_steps"] = steps
    return cfg


def test_apprentice_agent_mode_writes_tool_and_cleans(tmp_path, monkeypatch):
    from core import apprentice, builder
    tools = tmp_path / "tools"
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tools)
    monkeypatch.setattr(builder, "TOOLS_DIR", tools)
    seen = {}

    def fake(task, cfg, budget, step_limit, writable, wall_time=None):
        seen.update(task=task, step_limit=step_limit, writable=writable)
        (writable / "tests").mkdir(parents=True)
        (writable / "tool.py").write_text("def f():\n    return 1\n")
        (writable / "tests" / "test_tool.py").write_text(
            "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
            "import tool\n\ndef test_f():\n    assert tool.f() == 1\n")
        (writable / "kacak").symlink_to(tmp_path / "core")
        (writable / "__pycache__").mkdir()
        (writable / "__pycache__" / "x.pyc").write_bytes(b"0")
        return {"status": "Submitted", "note": "yazdım", "steps": 4, "seconds": 1.0, "commands": []}

    item = {"slug": "aracim", "title": "Aracım", "spec": "f() 1 döndürsün", "track": "self"}
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    ok, out = apprentice.run(item, _agent_cfg(), b, runner=fake)
    assert ok, out
    assert seen["writable"] == tools / "aracim" and seen["step_limit"] == 5
    assert "f() 1 döndürsün" in seen["task"] and "tools/aracim" in seen["task"]
    assert not (tools / "aracim" / "kacak").exists()
    assert not (tools / "aracim" / "__pycache__" / "x.pyc").exists()  # hosttaki test yeniden oluşturabilir
    assert log.tail(1)[0]["event"] == "apprentice_agent"


def test_apprentice_agent_mode_failure_hands_note_to_usta(tmp_path, monkeypatch):
    from core import apprentice, builder
    tools = tmp_path / "tools"
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tools)
    monkeypatch.setattr(builder, "TOOLS_DIR", tools)
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    ok, out = apprentice.run({"slug": "bos", "title": "Boş"}, _agent_cfg(), b,
                             runner=lambda *a, **k: {"status": "LimitsExceeded", "note": "yetişmedi",
                                                     "steps": 5, "seconds": 1, "commands": []})
    assert not ok
    assert "Çırak notu: yetişmedi" in out and "test yok" in out


def test_apprentice_falls_back_to_json_without_agent(tmp_path, monkeypatch):
    from core import apprentice
    called = []
    monkeypatch.setattr(apprentice.agent, "unavailable_reason", lambda cfg: "docker yok")
    monkeypatch.setattr(apprentice, "run_json", lambda item, cfg, budget: called.append(1) or (False, "json"))
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    assert apprentice.run({"slug": "x"}, _agent_cfg(), b) == (False, "json")
    assert called and log.tail(1)[0]["reason"] == "docker yok"


def test_apprentice_falls_back_when_agent_budget_low(tmp_path, monkeypatch):
    from core import apprentice
    monkeypatch.setattr(apprentice, "run_json", lambda item, cfg, budget: (False, "json"))
    b = Budget({"max_agent_requests_per_day": 3}, tmp_path / "b.json")
    out = apprentice.run({"slug": "x"}, _agent_cfg(steps=30), b, runner=lambda *a, **k: 1 / 0)
    assert out == (False, "json")
