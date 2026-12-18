import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from quota import board_usage, log_usage, render


def test_board_and_log_usage(tmp_path):
    b = tmp_path / "board"; b.mkdir()
    (b / "20261217-1349.json").write_text(json.dumps({
        "messages": [{"role": "kasif", "provider": "gemini"}, {"role": "tuccar", "model": "x"}],
        "decision": {"by": "claude"}}))
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(json.dumps(r) for r in [
        {"time": "2026-12-17T10:00:00+00:00", "event": "pr_opened", "built_by": "usta"},
        {"time": "2026-12-17T11:00:00+00:00", "event": "apprentice_agent", "steps": 7},
        "bozuk"]))
    u = board_usage(b) + log_usage(log)
    assert u[("20261217", "kasif", "gemini")] == 1
    assert u[("20261217", "yonetici", "claude")] == 1
    assert u[("20261217", "usta", "claude")] == 1
    assert u[("20261217", "cirak", "nvidia-agent")] == 7
    page = render(u)
    assert "claude</b> 2" in page and "17.12" in page
