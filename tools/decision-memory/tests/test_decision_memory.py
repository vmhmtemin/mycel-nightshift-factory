import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import decision_memory as dm


def _backlog(tmp_path):
    items = [
        {"slug": "council-json-repair", "title": "Konsey mesajı JSON onarımı", "status": "rejected",
         "source": "council:20261212-1950", "spec": "ham konsey mesajını onarır",
         "note": "Test kirliliğinden doğan sahte hatalara dayanıyordu; sorun çekirdekte çözüldü."},
        {"slug": "tool-registry-audit", "title": "Araç kayıt teşhisi", "status": "cancelled",
         "source": "council:20261212-2011", "spec": "x",
         "note": "Araç listesi Usta henüz çalışmadığı için boştu, arıza değildi."},
        {"slug": "log-panel", "title": "Log paneli", "status": "done", "note": "yok"},
    ]
    p = tmp_path / "backlog.json"
    p.write_text(json.dumps(items), encoding="utf-8")
    return dm.load_decisions(p)


def test_loads_only_archived_with_date(tmp_path):
    ds = _backlog(tmp_path)
    assert [d["slug"] for d in ds] == ["council-json-repair", "tool-registry-audit"]
    assert ds[0]["date"] == "2026-12-12"


def test_same_slug_matches_and_keeps_reason(tmp_path):
    hit = dm.match_decision({"slug": "council-json-repair", "title": "?", "spec": ""}, _backlog(tmp_path))
    assert hit and "sahte hatalara" in hit["reason"]


def test_different_slug_same_reason(tmp_path):
    p = {"slug": "parse-fixer", "title": "Mesaj düzeltici",
         "spec": "Test kirliliğinden doğan sahte hatalara karşı çekirdekte çözüldü diye geri dönen fikir."}
    hit = dm.match_decision(p, _backlog(tmp_path))
    assert hit and hit["slug"] == "council-json-repair"


def test_cancelled_matches(tmp_path):
    p = {"slug": "registry-check", "title": "Kayıt kontrolü",
         "spec": "Araç listesi boştu çünkü Usta henüz çalışmadı; arıza değildi."}
    hit = dm.match_decision(p, _backlog(tmp_path))
    assert hit and hit["status"] == "cancelled"


def test_no_match(tmp_path):
    p = {"slug": "disk-usage", "title": "Disk raporu", "spec": "Depo boyutunu ölçüp raporlayan küçük araç."}
    assert dm.match_decision(p, _backlog(tmp_path)) is None
