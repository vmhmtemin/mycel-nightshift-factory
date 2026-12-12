"""Mycel Log paneli: state/ dosyalarından tek dosyalık docs/index.html üretir."""
import html
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Rol -> (renk, görünen ad). Bilinmeyen roller gri çıkar.
ROLES = {
    "kasif": "#4cc9f0",
    "tuccar": "#f9c74f",
    "kullanici": "#90be6d",
    "supheci": "#f94144",
    "yonetici": "#c77dff",
    "dusunur": "#f8961e",
}
STATUS_COLORS = {"pending": "#f9c74f", "done": "#90be6d", "rejected": "#8b8f98",
                 "failed": "#f94144", "building": "#4cc9f0"}


def esc(value) -> str:
    """HTML'e güvenli metin."""
    return html.escape(str(value if value is not None else ""))


def read_jsonl(path: pathlib.Path) -> list[dict]:
    """JSONL dosyasını okur; bozuk satırları atlar."""
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def read_json(path: pathlib.Path, default):
    """JSON dosyasını okur; yoksa/bozuksa default döner."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_state(state: pathlib.Path) -> dict:
    """state/ altındaki üç kaynağı yükler."""
    boards = []
    for p in sorted((state / "board").glob("*.json")):
        b = read_json(p, None)
        if isinstance(b, dict):
            boards.append(b)
    backlog = read_json(state / "backlog.json", [])
    return {"log": read_jsonl(state / "log.jsonl"),
            "backlog": backlog if isinstance(backlog, list) else [],
            "boards": boards}


def short(text, n=160) -> str:
    """Metni n karaktere kısaltır."""
    text = str(text or "")
    return text if len(text) <= n else text[: n - 1] + "…"


def render_message(m: dict) -> str:
    """Tek konsey mesajı baloncuğu."""
    role = m.get("role", "")
    color = ROLES.get(role, "#8b8f98")
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in m.get("tags") or [])
    props = "".join(f'<div class="prop">💡 {esc(p.get("title") or p.get("slug"))}</div>'
                    for p in m.get("proposals") or [] if isinstance(p, dict))
    model = f'<span class="model">{esc(short_model(m.get("model")))}</span>' if m.get("model") else ""
    return (f'<div class="msg" style="--c:{color}"><div class="who">{esc(m.get("name") or role)}{model}'
            f'<time>{esc(str(m.get("time", ""))[11:16])}</time></div>'
            f'<div class="bubble">{esc(m.get("text"))}{tags}{props}</div></div>')


def short_model(model_id) -> str:
    """'minimaxai/minimax-m3.1-flash' -> 'minimax-m3.1-flash'."""
    return str(model_id).split("/")[-1]


def render_decision(d: dict) -> str:
    """Yönetici kararı (vurgulu)."""
    def names(key):
        return ", ".join(esc(x.get("slug", x) if isinstance(x, dict) else x) for x in d.get(key) or [])
    lines = [f'<div>{esc(d.get("summary"))}</div>']
    if names("approved"):
        lines.append(f'<div class="ok">✔ Onaylanan: {names("approved")}</div>')
    if names("rejected"):
        lines.append(f'<div class="no">✘ Reddedilen: {names("rejected")}</div>')
    model = f'<span class="model">{esc(short_model(d.get("model")))}</span>' if d.get("model") else ""
    return f'<div class="decision"><b>Yönetici kararı</b>{model}{"".join(lines)}</div>'


def render_boards(boards: list[dict]) -> str:
    """Turları yeniden eskiye doğru sohbet akışı olarak çizer."""
    if not boards:
        return '<p class="empty">Henüz konsey turu yok.</p>'
    parts = []
    for b in reversed(boards):
        msgs = "".join(render_message(m) for m in b.get("messages") or [])
        dec = render_decision(b["decision"]) if isinstance(b.get("decision"), dict) else ""
        parts.append(f'<details class="round" open><summary>Tur {esc(b.get("round"))}</summary>'
                     f'<div class="chat">{msgs}{dec}</div></details>')
    return "".join(parts)


def render_backlog(items: list[dict]) -> str:
    """Backlog tablosu."""
    if not items:
        return '<p class="empty">Backlog boş.</p>'
    rows = "".join(
        f'<tr><td>{esc(i.get("title") or i.get("slug"))}<small>{esc(i.get("slug"))}</small></td>'
        f'<td>{esc(i.get("track"))}</td><td>{esc(i.get("priority"))}</td>'
        f'<td><span class="st" style="--c:{STATUS_COLORS.get(i.get("status"), "#8b8f98")}">'
        f'{esc(i.get("status"))}</span></td><td>{esc(i.get("attempts", 0))}</td>'
        f'<td>{esc(short(i.get("note"), 90))}</td></tr>' for i in items)
    return ('<table><tr><th>İş</th><th>Hat</th><th>Öncelik</th><th>Durum</th><th>Deneme</th>'
            f'<th>Not</th></tr>{rows}</table>')


def render_events(events: list[dict], empty: str) -> str:
    """Olay listesi (yeniden eskiye)."""
    if not events:
        return f'<p class="empty">{esc(empty)}</p>'
    rows = "".join(
        f'<li><time>{esc(str(e.get("time", ""))[:16].replace("T", " "))}</time> '
        f'<b>{esc(e.get("item"))}</b> <span class="ev">{esc(e.get("event"))}</span>'
        f'{" — " + esc(short(e.get("reason") or e.get("url"))) if e.get("reason") or e.get("url") else ""}</li>'
        for e in reversed(events))
    return f"<ul>{rows}</ul>"


CSS = """
:root{color-scheme:dark}*{box-sizing:border-box}
body{margin:0;background:#0f1115;color:#e6e6e6;font:15px/1.5 system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:16px}
h1{font-size:22px}h2{font-size:17px;margin-top:32px;border-bottom:1px solid #2a2e37;padding-bottom:4px}
.empty,small,time{color:#8b8f98}small{display:block;font-size:12px}time{font-size:12px;margin-left:8px}.model{font-size:11px;font-weight:400;color:#8b8f98;border:1px solid #2c313a;border-radius:6px;padding:1px 6px;margin-left:8px}
.round{background:#161a21;border-radius:10px;margin:12px 0;padding:8px 12px}summary{cursor:pointer;color:#aab}
.chat{display:flex;flex-direction:column;gap:10px;padding:8px 0}
.who{color:var(--c);font-weight:600;font-size:13px}
.bubble{background:#1d222b;border-left:3px solid var(--c);border-radius:4px 12px 12px 12px;padding:8px 12px;margin-top:2px}
.tag{display:inline-block;margin:6px 4px 0 0;padding:0 8px;border-radius:9px;background:#2a2e37;font-size:12px}
.prop{margin-top:6px;font-size:13px;color:#c9c9c9}
.decision{background:#2a1f3d;border:1px solid #c77dff;border-radius:10px;padding:10px 14px}
.decision b{display:block;color:#c77dff;margin-bottom:4px}.ok{color:#90be6d}.no{color:#f94144}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:6px;border-bottom:1px solid #2a2e37;vertical-align:top}
.st{color:var(--c);border:1px solid var(--c);border-radius:9px;padding:0 8px;font-size:12px}
ul{list-style:none;padding:0}li{padding:4px 0;border-bottom:1px solid #20242c}.ev{color:#8b8f98}
"""


def render(state: dict) -> str:
    """Tüm sayfayı üretir."""
    log = state["log"]
    built = [e for e in log if e.get("event") == "pr_opened"]
    failed = [e for e in log if e.get("event") in ("build_failed", "pr_failed")]
    last = log[-1].get("time", "") if log else ""
    body = (
        f'<h1>🍄 Mycel Log</h1><small>Son kayıt: {esc(last)} · {len(log)} olay</small>'
        f'<h2>Konsey</h2>{render_boards(state["boards"])}'
        f'<h2>Backlog</h2>{render_backlog(state["backlog"])}'
        f'<h2>Son yapımlar</h2>{render_events(built[-10:], "Henüz açılmış PR yok.")}'
        f'<h2>Başarısız denemeler</h2>{render_events(failed[-10:], "Başarısız deneme yok.")}'
    )
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Mycel Log</title><style>{CSS}</style></head><body><main>{body}</main></body></html>')


def build(state_dir: pathlib.Path, out: pathlib.Path) -> pathlib.Path:
    """state_dir'i okuyup out dosyasına yazar."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(load_state(state_dir)), encoding="utf-8")
    return out


if __name__ == "__main__":
    target = build(ROOT / "state", ROOT / "docs" / "index.html")
    print(f"yazıldı: {target}", file=sys.stderr)
