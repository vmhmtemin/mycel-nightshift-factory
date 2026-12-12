import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from failure_digest import summarize


def run(tmp_path, lines):
    p = tmp_path / "log.jsonl"
    p.write_text("\n".join(l if isinstance(l, str) else json.dumps(l) for l in lines), encoding="utf-8")
    return summarize(p)


def test_build_failed_grouped(tmp_path):
    r = run(tmp_path, [
        {"event": "build_failed", "tool": "a", "reason": "x", "timestamp": "2026-01-01"},
        {"event": "build_failed", "tool": "a", "reason": "x", "timestamp": "2026-01-03"},
    ])
    assert "a: x — 2 kez, son: 2026-01-03" in r


def test_hook_failed_stage(tmp_path):
    r = run(tmp_path, [
        {"event": "hook_failed", "tool": "t", "stage": "council", "reason": "r", "time": "1"},
        {"event": "hook_failed", "tool": "t", "stage": "build", "reason": "r", "time": "2"},
    ])
    assert "araç t, aşama council: r — 1 kez" in r
    assert "araç t, aşama build: r — 1 kez" in r


def test_handoff_counts(tmp_path):
    r = run(tmp_path, [
        {"event": "apprentice_handoff", "item": "j", "time": "1"},
        {"event": "apprentice_handoff", "item": "j", "time": "2"},
    ])
    assert "- j — 2 kez, son: 2" in r


def test_owner_known_and_unknown(tmp_path):
    r = run(tmp_path, [
        {"event": "pr_opened", "item": "a", "built_by": "apprentice"},
        {"event": "pr_opened", "item": "b", "built_by": "master"},
        {"event": "pr_opened", "item": "c"},
    ])
    assert "- a: Çırak" in r and "- b: Usta" in r and "- c: bilinmiyor" in r


def test_bad_lines_counted(tmp_path):
    r = run(tmp_path, [
        "{bozuk",
        {"event": "build_failed", "tool": "a", "reason": "x"},
    ])
    assert "a: x — 1 kez" in r
    assert r.rstrip().endswith("Bozuk satır: 1")
