"""Testler: metin-fark-bulucu aracının dosya yapısı ve diff.js sözleşmesi.

Ağ kullanılmaz. Node yoksa diff.js mantıksal testleri atlanır.
"""

import sys
import pathlib
import subprocess
import shutil

# Aracın kök dizinine (tools/metin-fark-bulucu/) erişim için
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

TOOL_ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_DIR = TOOL_ROOT / "app"
DIFF_JS = APP_DIR / "diff.js"
INDEX_HTML = APP_DIR / "index.html"
STYLE_CSS = APP_DIR / "style.css"
APP_JS = APP_DIR / "app.js"
README_MD = TOOL_ROOT / "README.md"


def test_dosya_yapisi_var():
    """Gerekli dosyaların varlığını kontrol eder."""
    assert APP_DIR.is_dir(), f"app klasörü yok: {APP_DIR}"
    assert DIFF_JS.is_file(), f"diff.js yok: {DIFF_JS}"
    assert INDEX_HTML.is_file(), f"index.html yok: {INDEX_HTML}"
    assert STYLE_CSS.is_file(), f"style.css yok: {STYLE_CSS}"
    assert APP_JS.is_file(), f"app.js yok: {APP_JS}"
    assert README_MD.is_file(), f"README.md yok: {README_MD}"


def test_diff_js_var_ve_bos_degil():
    """diff.js dosyası var ve boş değil."""
    assert DIFF_JS.is_file()
    content = DIFF_JS.read_text(encoding="utf-8")
    assert len(content.strip()) > 0, "diff.js boş"


def test_index_html_sifir_ag_istegi():
    """index.html'de fetch, XMLHttpRequest, $.ajax gibi ağ çağrısı yok."""
    content = INDEX_HTML.read_text(encoding="utf-8")
    assert "fetch(" not in content, "index.html'de fetch kullanımı var"
    assert "XMLHttpRequest" not in content, "index.html'de XMLHttpRequest kullanımı var"
    assert "$.ajax" not in content, "index.html'de $.ajax kullanımı var"


def test_app_js_sifir_ag_istegi():
    """app.js'de ağ çağrısı yok."""
    content = APP_JS.read_text(encoding="utf-8")
    assert "fetch(" not in content, "app.js'de fetch kullanımı var"
    assert "XMLHttpRequest" not in content, "app.js'de XMLHttpRequest kullanımı var"
    assert "$.ajax" not in content, "app.js'de $.ajax kullanımı var"


def test_readme_var():
    """README.md var ve içeriği var."""
    assert README_MD.is_file()
    content = README_MD.read_text(encoding="utf-8")
    assert len(content.strip()) > 0, "README.md boş"


def test_diff_js_temel_sozlesme():
    """diff.js Diff nesnesini dışa aktarır ve diffLines/diffWords metodları var."""
    node = shutil.which("node")
    if node is None:
        import pytest
        pytest.skip("Node.js yok, diff.js mantıksal testleri atlanıyor")

    script = """
const Diff = require('./app/diff.js');
console.log(typeof Diff);
console.log(typeof Diff.diffLines);
console.log(typeof Diff.diffWords);
const result = Diff.diffLines('a\\nb\\nc', 'a\\nx\\nc');
console.log(JSON.stringify(result));
"""
    result = subprocess.run(
        [node, "-e", script],
        cwd=str(TOOL_ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"diff.js çalıştırılamadı: {result.stderr}"
    output = result.stdout.strip().split("\n")
    assert "object" in output[0], "Diff nesnesi dışa aktarılmadı"
    assert "function" in output[1], "diffLines fonksiyonu yok"
    assert "function" in output[2], "diffWords fonksiyonu yok"


def test_diff_lines_basit():
    """diffLines temel işlevselliğini test eder."""
    node = shutil.which("node")
    if node is None:
        import pytest
        pytest.skip("Node.js yok, diff.js mantıksal testleri atlanıyor")

    script = """
const Diff = require('./app/diff.js');
const result = Diff.diffLines('merhaba\\ndünya', 'merhaba\\n Dünya');
console.log(JSON.stringify(result));
"""
    result = subprocess.run(
        [node, "-e", script],
        cwd=str(TOOL_ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"diffLines çalıştırılamadı: {result.stderr}"
    import json
    data = json.loads(result.stdout.strip())
    assert isinstance(data, list)
    assert len(data) > 0
    assert "type" in data[0]
    assert data[0]["type"] in ("equal", "add", "delete")


def _node(script):
    """Node ile diff.js üzerinde betik çalıştırır, JSON çıktıyı döndürür."""
    import json
    import pytest
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js yok")
    r = subprocess.run([node, "-e", "const Diff=require('./app/diff.js');" + script],
                       cwd=str(TOOL_ROOT), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_diff_rows_degisiklik_ciftlenir():
    """Silinen+eklenen satır 'change' olur ve kelime farkı taşır."""
    rows = _node("console.log(JSON.stringify(Diff.diffRows('a\\nb c\\nd','a\\nb x\\nd')))")
    assert [r["type"] for r in rows] == ["equal", "change", "equal"]
    types = {w["text"]: w["type"] for w in rows[1]["words"]}
    assert types["c"] == "delete" and types["x"] == "add"


def test_diff_bos_ve_crlf():
    """Boş metin 0 satırdır; CRLF farkı yaratmaz."""
    r = _node("console.log(JSON.stringify([Diff.diffRows('', 'x').map(r=>r.type),"
              "Diff.diffRows('a\\r\\nb','a\\nb').map(r=>r.type)]))")
    assert r == [["add"], ["equal", "equal"]]


def test_diff_satir_siniri_reddedilir():
    """5000 satırdan büyük girdi reddedilir."""
    r = _node("const big='x\\n'.repeat(2600);"
              "let e=null;try{Diff.diffRows(big,big)}catch(x){e=x.message}"
              "console.log(JSON.stringify([Diff.tooLarge(big,big),e]))")
    assert r[0] is True and "büyük" in r[1]


def test_innerhtml_yok():
    """Arayüz ve diff kodu innerHTML kullanmaz."""
    assert "innerHTML" not in APP_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in DIFF_JS.read_text(encoding="utf-8")


def test_diff_words_basit():
    """diffWords temel işlevselliğini test eder."""
    node = shutil.which("node")
    if node is None:
        import pytest
        pytest.skip("Node.js yok, diff.js mantıksal testleri atlanıyor")

    script = """
const Diff = require('./app/diff.js');
const result = Diff.diffWords('merhaba dünya', 'merhaba Dünya');
console.log(JSON.stringify(result));
"""
    result = subprocess.run(
        [node, "-e", script],
        cwd=str(TOOL_ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"diffWords çalıştırılamadı: {result.stderr}"
    import json
    data = json.loads(result.stdout.strip())
    assert isinstance(data, list)
    assert len(data) > 0
    assert "text" in data[0]
    assert "type" in data[0]
    assert data[0]["type"] in ("equal", "add", "delete")
