import sys, pathlib, json, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from vitrin import publish


def make_app(tools, slug, title="Araç", extra=None):
    app = tools / slug / "app"; app.mkdir(parents=True)
    (app / "index.html").write_text("<h1>x</h1>")
    (app / "logic.js").write_text("export const a = 1;")
    (tools / slug / "app.json").write_text(json.dumps({"title": title, "description": "kısa"}))
    for name, body in (extra or {}).items():
        (app / name).write_text(body)


def test_publish_copies_and_lists(tmp_path):
    tools, out = tmp_path / "tools", tmp_path / "apps"
    make_app(tools, "renk-donusturucu", "Renk dönüştürücü", {"gizli.py": "x", "stil.css": "a{}"})
    (tools / "self-araci").mkdir()   # app klasörü yok: yayınlanmaz
    assert publish(tools, out) == ["renk-donusturucu"]
    assert (out / "renk-donusturucu" / "logic.js").exists()
    assert (out / "renk-donusturucu" / "stil.css").exists()
    assert not (out / "renk-donusturucu" / "gizli.py").exists()   # izinli tür değil
    assert "Renk dönüştürücü" in (out / "index.html").read_text()


def test_removed_app_disappears_and_title_is_escaped(tmp_path):
    tools, out = tmp_path / "tools", tmp_path / "apps"
    make_app(tools, "a", "<script>kötü</script>")
    publish(tools, out)
    assert "<script>kötü" not in (out / "index.html").read_text()
    import shutil; shutil.rmtree(tools / "a")
    assert publish(tools, out) == [] and not (out / "a").exists()
    assert "Henüz araç yok" in (out / "index.html").read_text()


def test_symlinks_are_not_copied(tmp_path):
    tools, out = tmp_path / "tools", tmp_path / "apps"
    make_app(tools, "a")
    os.symlink("/etc/passwd", tools / "a" / "app" / "sizinti.txt")
    publish(tools, out)
    assert not (out / "a" / "sizinti.txt").exists()
