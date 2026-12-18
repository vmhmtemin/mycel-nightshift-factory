import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import date
import scout

TODAY = date(2026, 12, 16)


def item(i):
    return {"full_name": f"o/repo{i}", "stargazers_count": i, "language": "Python",
            "license": {"spdx_id": "MIT"}, "description": f"d{i}",
            "html_url": f"https://github.com/o/repo{i}"}


def setup(tmp_path, kws=("a", "b")):
    k = tmp_path / "k.json"
    k.write_text(json.dumps(list(kws)))
    b = tmp_path / "b.json"
    b.write_text(json.dumps([{"title": "repo3 aracı"}]))
    return dict(keywords_path=str(k), out_html=str(tmp_path / "p.html"), out_md=None,
                state_path=str(tmp_path / "s.json"), today=TODAY, backlog_path=str(b),
                sleep=lambda s: None, ideas_path=tmp_path / "pulse.json")


def test_query():
    q = scout.build_query("x", TODAY)
    assert q == "x created:>2026-12-09" and "pushed:" not in q
    assert "sort=stars" in scout.build_url("x", TODAY)


def test_state_skips_fetch(tmp_path):
    kw = setup(tmp_path)
    pathlib.Path(kw["state_path"]).write_text(json.dumps({"last_report": "2026-12-16"}))

    def boom(url):
        raise AssertionError("ağa çıkılmamalı")
    assert scout.run_scout(fetch=boom, **kw) == 0
    assert not pathlib.Path(kw["out_html"]).exists()


def test_success(tmp_path):
    kw = setup(tmp_path, ["a"])
    fake = lambda u: {"items": [item(i) for i in range(15)]}
    scout.run_scout(fetch=fake, **kw)
    state = json.loads(pathlib.Path(kw["state_path"]).read_text())
    assert state["last_report"] == "2026-12-16"
    repos = scout.search_repos("a", TODAY, fake, ["repo3 aracı"])
    assert len(repos) == 10
    r = repos[3]
    assert (r["stars"], r["language"], r["license"], r["description"],
            r["matched_backlog"]) == (3, "Python", "MIT", "d3", True)
    assert not repos[4]["matched_backlog"]


def test_rate_limit_first(tmp_path):
    kw = setup(tmp_path, ["a", "b", "c"])
    calls = []

    def f(u):
        calls.append(u)
        raise scout.RateLimited("HTTP 429")
    scout.run_scout(fetch=f, **kw)
    assert len(calls) == 2  # bir kez bekleyip yeniden dener, sonra durur
    assert not pathlib.Path(kw["state_path"]).exists()
    assert not pathlib.Path(kw["out_html"]).exists()


def test_rate_limit_after_success(tmp_path):
    kw = setup(tmp_path, ["a", "b", "c"])
    kw["out_md"] = str(tmp_path / "r.md")
    n = []

    def f(u):
        n.append(1)
        if len(n) in (2, 3):
            raise scout.RateLimited("HTTP 403")
        return {"items": [item(1)]}
    scout.run_scout(fetch=f, **kw)
    assert len(n) == 3
    assert "hız sınırı" in pathlib.Path(kw["out_html"]).read_text()
    assert "HATA" in (tmp_path / "r.md").read_text()


def test_time_budget(tmp_path):
    kw = setup(tmp_path, ["a", "b", "c"])
    t = iter([0, 0, 200, 200, 200, 200])
    scout.run_scout(fetch=lambda u: {"items": []}, clock=lambda: next(t), **kw)
    assert "Atlanan" in pathlib.Path(kw["out_html"]).read_text()


def test_html_escaped():
    rep = {"date": "2026-12-16", "keywords": ["<k>"], "skipped_keywords": [], "errors": [],
           "repos": [{"name": "<script>x</script>", "stars": 1, "language": None,
                      "license": None, "description": "<img src=x onerror=1>",
                      "url": "https://github.com/a/b", "matched_backlog": False}]}
    h = scout.render_html(rep)
    assert "<script" not in h and "<img" not in h and "&lt;script&gt;" in h
    assert "<link" not in h and "src=" not in h.replace("src=x", "")


def test_retry_recovers_and_writes_ideas(tmp_path):
    kw = setup(tmp_path, ["a"])
    n = []

    def f(u):
        n.append(1)
        if len(n) == 1:
            raise scout.RateLimited("HTTP 403")
        return {"items": [dict(item(2), description="çok\n  uzun " + "x" * 300)]}
    scout.run_scout(fetch=f, **kw)
    ideas = json.loads((tmp_path / "pulse.json").read_text())
    assert ideas["repos"][0]["name"] == "o/repo2"
    assert len(ideas["repos"][0]["description"]) <= 120 and "\n" not in ideas["repos"][0]["description"]
