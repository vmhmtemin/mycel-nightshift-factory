"""app/logic.js için node:test testlerini pytest içinden çalıştırır (ağsız)."""
import pathlib
import shutil
import subprocess

import pytest

TEST_FILE = pathlib.Path(__file__).resolve().parent / "logic.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="node yok")
def test_logic_js_node_testleri_geciyor():
    r = subprocess.run(["node", "--test", str(TEST_FILE)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_uygulama_dosyalari_var():
    app = TEST_FILE.parents[1] / "app"
    for name in ("index.html", "logic.js", "app.json"):
        assert (app / name).is_file()
