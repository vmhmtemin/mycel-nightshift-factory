import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import build  # noqa: E402


def make_state(tmp_path):
    st = tmp_path / "state"
    (st / "board").mkdir(parents=True)
    events = [
        {"time": "2026-12-12T19:26:14+00:00", "event": "council_done", "round": "r1"},
        {"time": "2026-12-12T20:00:00+00:00", "event": "pr_opened", "item": "tool-a", "url": "http://x/1"},
        {"time": "2026-12-12T21:00:00+00:00", "event": "build_failed", "item": "tool-b", "reason": "testler kırıldı"},
    ]
    (st / "log.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\nbozuk{\n", encoding="utf-8")
    (st / "backlog.json").write_text(json.dumps([
        {"slug": "tool-a", "title": "Araç A", "track": "self", "priority": 3, "status": "pending", "attempts": 1}]),
        encoding="utf-8")
    (st / "board" / "r1.json").write_text(json.dumps({
        "round": "r1",
        "messages": [
            {"role": "kasif", "name": "Kâşif", "time": "2026-12-12T19:51:07+00:00",
             "text": "Merhaba <b>dünya</b>", "tags": ["para"], "proposals": [{"slug": "p", "title": "Öneri P"}]},
            {"role": "supheci", "name": "Şüpheci", "text": "Şüpheliyim", "tags": [], "proposals": []},
        ],
        "decision": {"summary": "Karar özeti", "approved": [{"slug": "p"}], "rejected": []},
    }), encoding="utf-8")
    return st


def test_html_generated_with_messages(tmp_path):
    st = make_state(tmp_path)
    out = build.build(st, tmp_path / "docs" / "index.html")
    page = out.read_text(encoding="utf-8")
    assert page.startswith("<!doctype html>")
    assert "Şüpheliyim" in page and "Öneri P" in page and "Karar özeti" in page
    assert "Araç A" in page
    assert "tool-a" in page and "http://x/1" in page
    assert "tool-b" in page and "testler kırıldı" in page


def test_html_is_escaped_and_self_contained(tmp_path):
    page = build.render(build.load_state(make_state(tmp_path)))
    assert "<b>dünya</b>" not in page and "&lt;b&gt;dünya" in page
    assert "http://" not in page.replace("http://x/1", "")
    assert "<script" not in page and "<link" not in page


def test_decision_after_messages(tmp_path):
    page = build.render(build.load_state(make_state(tmp_path)))
    assert page.index("Şüpheliyim") < page.index("Yönetici kararı")


def test_empty_state(tmp_path):
    page = build.render(build.load_state(tmp_path / "yok"))
    assert "Henüz konsey turu yok" in page and "Backlog boş" in page
