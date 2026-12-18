"""GitHub Pulse Scout: son 7 günde oluşturulan yükselen repoları anonim arar ve docs/pulse.html yazar."""
import argparse
import html
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
API = "https://api.github.com/search/repositories"
MAX_KEYWORDS = 5
PER_KEYWORD = 10
SLEEP_SECONDS = 6.0
RETRY_WAIT = 30.0     # hız sınırında bir kez bekleyip yeniden dene
TIME_BUDGET = 100.0
IDEAS_PATH = ROOT / "state" / "pulse.json"
RATE_NOTE = "Anonim GitHub aramasında dakikada 10 istek sınırı vardır; bu 5 kelimeye yeter."


class RateLimited(Exception):
    """403/429 yanıtında yükseltilir."""


def fetch_json(url: str, timeout: float = 15.0) -> dict:
    """GitHub API'den JSON alır (anahtarsız). 403/429 için RateLimited yükseltir."""
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "mycel-pulse-scout"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise RateLimited(f"HTTP {e.code}") from e
        raise


def build_query(keyword: str, today: date) -> str:
    """Son 7 günde oluşturulmuş repolar için arama sorgusu."""
    return f"{keyword} created:>{today - timedelta(days=7)}"


def build_url(keyword: str, today: date) -> str:
    """Arama API adresi."""
    q = urllib.parse.urlencode({"q": build_query(keyword, today), "sort": "stars",
                                "order": "desc", "per_page": PER_KEYWORD})
    return f"{API}?{q}"


def load_backlog_texts(path: Path) -> list[str]:
    """Backlog listesinden name/title/repo/slug metinlerini küçük harfle toplar."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if isinstance(item, dict):
            for k in ("name", "title", "repo", "slug"):
                v = item.get(k)
                if isinstance(v, str) and v.strip():
                    out.append(v.strip().lower())
    return out


def matches_backlog(repo: dict, texts: list[str]) -> bool:
    """Repo adı backlog metinlerinden biriyle örtüşüyor mu."""
    full = (repo.get("full_name") or "").lower()
    short = full.split("/")[-1]
    return any(t == full or t == short or (len(short) > 3 and short in t) for t in texts)


def search_repos(keyword: str, today: date, fetch: Callable[[str], dict],
                 backlog: list[str] | None = None) -> list[dict]:
    """Bir kelime için en fazla 10 repo özeti döndürür."""
    data = fetch(build_url(keyword, today))
    repos = []
    for it in (data.get("items") or [])[:PER_KEYWORD]:
        lic = it.get("license") or {}
        repos.append({
            "name": it.get("full_name", ""),
            "stars": int(it.get("stargazers_count") or 0),
            "language": it.get("language"),
            "license": lic.get("spdx_id") or lic.get("name"),
            "description": it.get("description"),
            "url": it.get("html_url", ""),
            "matched_backlog": matches_backlog(it, backlog or []),
        })
    return repos


def render_markdown(report: dict) -> str:
    """Raporu markdown olarak yazar."""
    lines = [f"# GitHub Pulse {report['date']}", "", f"> {RATE_NOTE}", ""]
    for e in report["errors"]:
        lines.append(f"- HATA: {e}")
    if report["skipped_keywords"]:
        lines.append("- Atlanan kelimeler: " + ", ".join(report["skipped_keywords"]))
    lines.append("")
    for r in report["repos"]:
        mark = " (backlog eşleşmesi)" if r["matched_backlog"] else ""
        lines.append(f"- [{r['name']}]({r['url']}) ★{r['stars']} {r['language'] or '-'} "
                     f"{r['license'] or '-'}{mark}: {r['description'] or ''}")
    return "\n".join(lines) + "\n"


def render_html(report: dict) -> str:
    """Raporu tek dosya, dış kaynaksız, kaçışlı HTML olarak yazar."""
    e = html.escape
    rows = []
    for r in report["repos"]:
        url = r["url"] if r["url"].startswith("https://") else ""
        rows.append(
            f"<tr><td><a href=\"{e(url)}\">{e(r['name'])}</a></td><td>{r['stars']}</td>"
            f"<td>{e(r['language'] or '-')}</td><td>{e(r['license'] or '-')}</td>"
            f"<td>{e(r['description'] or '')}</td><td>{'evet' if r['matched_backlog'] else ''}</td></tr>")
    notes = [f"<p>{e(RATE_NOTE)}</p>"]
    notes += [f"<p class=\"err\">Hata: {e(x)}</p>" for x in report["errors"]]
    if report["skipped_keywords"]:
        notes.append(f"<p>Atlanan kelimeler: {e(', '.join(report['skipped_keywords']))}</p>")
    return (
        "<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\">"
        "<title>GitHub Pulse</title><style>body{font-family:sans-serif;margin:2em}"
        "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}"
        ".err{color:#b00}</style></head><body>"
        f"<h1>GitHub Pulse</h1><section data-date=\"{e(report['date'])}\">"
        f"<h2>{e(report['date'])}</h2><p>Kelimeler: {e(', '.join(report['keywords']))}</p>"
        + "".join(notes)
        + "<table><tr><th>Repo</th><th>★</th><th>Dil</th><th>Lisans</th><th>Açıklama</th>"
        "<th>Backlog</th></tr>" + "".join(rows) + "</table></section></body></html>\n")


def _last_report_date(state_path: Path) -> str | None:
    """Durum dosyasındaki son rapor tarihi."""
    try:
        return json.loads(Path(state_path).read_text(encoding="utf-8")).get("last_report")
    except (OSError, ValueError, AttributeError):
        return None


def run_scout(keywords_path: str, out_html: str, out_md: str | None, state_path: str,
              today: date | None = None, fetch: Callable[[str], dict] = fetch_json,
              backlog_path: str | None = None, sleep: Callable[[float], None] = time.sleep,
              clock: Callable[[], float] = time.monotonic,
              ideas_path: Path | None = None) -> int:
    """Taramayı yapar; günde bir kez. En az bir kelime başarılıysa rapor yazılır ve tarih kaydedilir."""
    today = today or datetime.now(timezone.utc).date()
    if _last_report_date(Path(state_path)) == today.isoformat():
        return 0
    try:
        kws = json.loads(Path(keywords_path).read_text(encoding="utf-8"))
        kws = [k for k in kws if isinstance(k, str) and k.strip()][:MAX_KEYWORDS]
    except (OSError, ValueError, TypeError):
        print("keywords okunamadı", file=sys.stderr)
        return 1
    backlog = load_backlog_texts(Path(backlog_path or ROOT / "state" / "backlog.json"))
    report = {"date": today.isoformat(), "keywords": kws, "repos": [],
              "skipped_keywords": [], "errors": []}
    start, seen, stopped, ok, first = clock(), set(), False, 0, True
    for kw in kws:
        if stopped or clock() - start + SLEEP_SECONDS > TIME_BUDGET:
            report["skipped_keywords"].append(kw)
            continue
        if not first:
            sleep(SLEEP_SECONDS)
        first = False
        try:
            try:
                repos = search_repos(kw, today, fetch, backlog)
            except RateLimited:
                # Paylaşılan Actions IP'leri anonim limiti doldurmuş olabilir: bir kez bekle.
                if clock() - start + RETRY_WAIT > TIME_BUDGET:
                    raise
                sleep(RETRY_WAIT)
                repos = search_repos(kw, today, fetch, backlog)
            ok += 1
        except RateLimited as e:
            report["errors"].append(f"{kw}: hız sınırı ({e}); kalan kelimeler atlandı")
            report["skipped_keywords"].append(kw)
            stopped = True
            continue
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
            report["errors"].append(f"{kw}: {e}")
            continue
        for r in repos:
            if r["name"] not in seen:
                seen.add(r["name"])
                report["repos"].append(r)
    report["repos"].sort(key=lambda r: -r["stars"])
    if not ok:
        print("; ".join(report["errors"]) or "hiç kelime taranamadı", file=sys.stderr)
        return 0
    Path(out_html).parent.mkdir(parents=True, exist_ok=True)
    Path(out_html).write_text(render_html(report), encoding="utf-8")
    if out_md:
        Path(out_md).write_text(render_markdown(report), encoding="utf-8")
    Path(state_path).write_text(json.dumps({"last_report": today.isoformat()}), encoding="utf-8")
    write_ideas(report, ideas_path)
    return 0


def write_ideas(report: dict, path: Path | None = None) -> None:
    """Konseyin okuyacağı kısa, temizlenmiş liste (state/pulse.json).

    Açıklamalar yabancıların yazdığı metindir: kısaltılır, tek satıra indirilir; konsey bunları
    bilgi olarak okur, talimat olarak değil.
    """
    path = path or IDEAS_PATH
    items = [{"name": r["name"], "url": r["url"], "stars": r["stars"],
              "language": r.get("language"),
              "description": " ".join(str(r.get("description") or "").split())[:120]}
             for r in report["repos"][:25]]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": report["date"], "repos": items},
                               ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """CLI girişi."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--keywords", default=str(HERE / "keywords.json"))
    p.add_argument("--html", default=str(ROOT / "docs" / "pulse.html"))
    p.add_argument("--state", default=str(ROOT / "docs" / "pulse-state.json"))
    p.add_argument("--out", default=None, help="isteğe bağlı markdown çıktısı")
    a = p.parse_args(argv)
    return run_scout(a.keywords, a.html, a.out, a.state)


if __name__ == "__main__":
    sys.exit(main())
