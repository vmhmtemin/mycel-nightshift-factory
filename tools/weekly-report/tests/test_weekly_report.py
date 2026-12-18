import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import datetime, timezone
from weekly_report import report

NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)


def test_counts_only_last_week():
    recs = [
        {"time": "2026-12-17T10:00:00+00:00", "event": "council_done", "by": "claude", "added": ["x"]},
        {"time": "2026-12-16T10:00:00+00:00", "event": "council_done", "by": "nvidia", "added": []},
        {"time": "2026-12-01T10:00:00+00:00", "event": "council_done", "by": "claude", "added": ["eski"]},
        {"time": "2026-12-17T11:00:00+00:00", "event": "pr_opened", "item": "x", "built_by": "cirak", "url": "u"},
    ]
    out = report(recs, NOW)
    assert "Konsey turu: 2 (Yönetici Claude'a çıktı: 1)" in out
    assert "(x)" in out and "eski" not in out
    assert "- x: Çırak — u" in out


def test_bad_time_is_ignored():
    assert "Konsey turu: 0" in report([{"time": "bozuk", "event": "council_done"}], NOW)
