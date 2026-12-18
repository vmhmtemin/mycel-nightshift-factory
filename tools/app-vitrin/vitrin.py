"""Vitrin: merge edilmiş app hattı araçlarını yayınlar.

tools/<slug>/app/ klasörü olan her aracı docs/apps/<slug>/ altına kopyalar ve
docs/apps/index.html vitrin sayfasını üretir. Ağ kullanmaz, sadece tools/ okur ve docs/apps/ yazar.
"""
from __future__ import annotations

import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWED = {".html", ".js", ".mjs", ".css", ".svg", ".png", ".json", ".txt", ".ico", ".webp"}
MAX_BYTES = 300_000


def find_apps(tools_dir: Path) -> list[dict]:
    """app/index.html'i olan araçlar ve app.json bilgileri."""
    apps = []
    for d in sorted(p for p in Path(tools_dir).iterdir() if p.is_dir()):
        if not (d / "app" / "index.html").is_file():
            continue
        meta = {}
        try:
            meta = json.loads((d / "app.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        apps.append({"slug": d.name,
                     "title": str(meta.get("title") or d.name)[:80],
                     "description": str(meta.get("description") or "")[:200]})
    return apps


def copy_app(src: Path, dst: Path) -> int:
    """app/ klasörünü güvenli dosya türleriyle kopyalar (bağlantı ve büyük dosya yok)."""
    if dst.exists():
        shutil.rmtree(dst)
    n = 0
    for f in sorted(src.rglob("*")):
        if f.is_symlink() or not f.is_file() or f.suffix.lower() not in ALLOWED:
            continue
        if f.stat().st_size > MAX_BYTES:
            continue
        out = dst / f.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out)
        n += 1
    return n


def render_index(apps: list[dict]) -> str:
    cards = "".join(
        f'<a class="kart" href="{html.escape(a["slug"])}/"><b>{html.escape(a["title"])}</b>'
        f'<span>{html.escape(a["description"])}</span></a>' for a in apps)
    return f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mycel araçları</title>
<style>
body{{margin:0;font:16px/1.5 system-ui,sans-serif;background:#0f1115;color:#e7e9ee}}
main{{max-width:760px;margin:0 auto;padding:32px 20px}}
h1{{font-size:28px;margin:0 0 24px}}
.kart{{display:block;padding:16px 18px;margin:0 0 12px;border:1px solid #2a2f3a;border-radius:12px;
color:inherit;text-decoration:none;background:#161a22}}
.kart:hover{{border-color:#5b8cff}}
.kart span{{display:block;color:#9aa3b2;font-size:14px}}
</style>
<main><h1>Mycel araçları</h1>{cards or "<p>Henüz araç yok.</p>"}</main></html>
"""


def publish(tools_dir: Path, out_dir: Path) -> list[str]:
    apps = find_apps(tools_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    live = {a["slug"] for a in apps}
    for old in out_dir.iterdir():  # artık olmayan araçları kaldır
        if old.is_dir() and old.name not in live:
            shutil.rmtree(old)
    for a in apps:
        copy_app(Path(tools_dir) / a["slug"] / "app", out_dir / a["slug"])
    (out_dir / "index.html").write_text(render_index(apps), encoding="utf-8")
    return [a["slug"] for a in apps]


def main() -> int:
    publish(ROOT / "tools", ROOT / "docs" / "apps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
