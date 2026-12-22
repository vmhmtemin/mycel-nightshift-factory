"""app/generator.js testleri: gerçek JS kodu Node ile çalıştırılır (ağ yok)."""

import json
import pathlib
import shutil
import subprocess

import pytest

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js bulunamadı")

IMAGE = {"type": "image", "url": "https://example.com/a.jpg", "title": "Bir"}
COLOR = {"type": "color", "color": "#ff0000", "title": "İki"}

# Üretilen betiği sahte bir DOM'da çalıştırır ve her adımda görünen slaytı kaydeder.
FAKE_DOM = r"""
const vm = require('vm');
const el = () => ({ hidden: false, on: {},
  setAttribute() {},
  addEventListener(k, f) { this.on[k] = f; } });
const html = require(process.argv[1]).buildCarousel(input.slides, input.options);
const count = (re) => Array.from({ length: (html.match(re) || []).length }, el);
const found = {
  '.mk-slide': count(/class="mk-slide"/g),
  '.mk-dot': count(/class="mk-dot"/g),
  '.mk-prev': count(/mk-arrow mk-prev"/g),
  '.mk-next': count(/mk-arrow mk-next"/g),
};
let tick = null, delay = null;
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0], {
  document: { currentScript: { previousElementSibling: { querySelectorAll: (s) => found[s] } } },
  setInterval: (f, ms) => { tick = f; delay = ms; return 1; },
  clearInterval: () => {},
});
const trace = [];
const record = () => trace.push(found['.mk-slide'].findIndex((s) => !s.hidden));
found['.mk-next'][0].on.click(); record();
found['.mk-prev'][0].on.click(); record();
found['.mk-prev'][0].on.click(); record();
found['.mk-dot'][1].on.click(); record();
if (tick) { tick(); record(); }
result = { trace, delay };
"""


def run_js(body, data=None):
    """Verilen JS gövdesini çalıştırır; `result` değişkenini döndürür."""
    script = (
        f"const input = {json.dumps(data)}; let result;\n{body}\n"
        "process.stdout.write(JSON.stringify(result));"
    )
    done = subprocess.run(
        [NODE, "-e", script, str(APP / "generator.js")],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def build(slides, **options):
    """buildCarousel çıktısını döndürür."""
    return run_js(
        "result = require(process.argv[1]).buildCarousel(input.slides, input.options);",
        {"slides": slides, "options": options},
    )


@needs_node
def test_url_rules():
    good = ["https://example.com/a.jpg", "HTTP://example.com/a", "a.jpg", "./img/a.png",
            "../a.png", "/static/a.png", "a.jpg?t=12:30"]
    bad = ["", "   ", "javascript:alert(1)", "JaVaScRiPt:alert(1)", "java\tscript:alert(1)",
           "data:image/png;base64,AA", "ftp://example.com/a", "file:///etc/passwd",
           "//example.com/a", "\\\\example.com\\a", "#ff0000", "http://"]
    result = run_js(
        "const k = require(process.argv[1]); result = input.map((u) => k.isSafeUrl(u));",
        good + bad,
    )
    assert result == [True] * len(good) + [False] * len(bad)


@needs_node
def test_image_and_color_slides():
    code = build([IMAGE, COLOR])
    assert '<img src="https://example.com/a.jpg" alt="Bir">' in code
    assert 'style="background:#ff0000"' in code
    assert code.index("Bir") < code.index("İki")


@needs_node
def test_title_and_url_are_escaped():
    slide = {"type": "image", "url": 'a.jpg?x="onerror="alert(1)',
             "title": "</script><img src=x onerror='alert(1)'>"}
    code = build([slide])
    assert "<img src=x" not in code
    assert 'x="onerror' not in code
    assert code.count("</script>") == 1
    assert "&lt;/script&gt;" in code
    assert "&quot;onerror=&quot;" in code


@needs_node
def test_invalid_slides_are_skipped():
    bad = {"type": "image", "url": "javascript:alert(1)", "title": "Kötü"}
    bad_color = {"type": "color", "color": 'red" onclick="x', "title": "Kötü"}
    code = build([bad, bad_color, IMAGE])
    assert "Kötü" not in code
    assert "javascript:" not in code
    assert build([bad]) == ""
    assert build([]) == ""


@needs_node
def test_at_most_ten_slides():
    assert build([COLOR] * 12).count('class="mk-slide"') == 10


@needs_node
def test_arrows_and_dots_toggle():
    markers = ('class="mk-arrow mk-prev"', 'class="mk-dots"')
    full = build([IMAGE, COLOR])
    bare = build([IMAGE, COLOR], arrows=False, dots=False)
    single = build([IMAGE])
    for marker in markers:
        assert marker in full
        assert marker not in bare
        assert marker not in single


@needs_node
@pytest.mark.parametrize("options, delay, trace", [
    ({"autoplay": True, "seconds": 3}, 3000, [1, 0, 2, 1, 2]),
    ({"autoplay": True, "seconds": "abc"}, 5000, [1, 0, 2, 1, 2]),
    ({"autoplay": True, "seconds": 999}, 60000, [1, 0, 2, 1, 2]),
    ({"autoplay": False}, None, [1, 0, 2, 1]),
])
def test_generated_script_navigates(options, delay, trace):
    result = run_js(FAKE_DOM, {"slides": [IMAGE, COLOR, COLOR], "options": options})
    assert result == {"trace": trace, "delay": delay}


def test_app_has_no_external_dependencies():
    page = (APP / "index.html").read_text(encoding="utf-8")
    assert 'src="http' not in page
    assert 'href="http' not in page
    assert 'sandbox="allow-scripts"' in page
    for name in ("generator.js", "script.js"):
        assert (APP / name).is_file()
        assert f'src="{name}"' in page


@needs_node
def test_ui_script_syntax():
    done = subprocess.run([NODE, "--check", str(APP / "script.js")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
