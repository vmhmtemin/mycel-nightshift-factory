import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

APP_DIR = pathlib.Path(__file__).resolve().parents[1] / "app"
APP_JS = APP_DIR / "app.js"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node yok")


def call(fn, *args):
    """app.js içindeki bir fonksiyonu node ile çağırıp JSON sonucunu döndürür."""
    js = (
        f"const api = require({json.dumps(str(APP_JS))});"
        f"console.log(JSON.stringify(api[{json.dumps(fn)}](...{json.dumps(list(args))})));"
    )
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=15)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_app_files_exist():
    for name in ("index.html", "app.js", "style.css"):
        assert (APP_DIR / name).is_file(), name


def test_no_external_urls():
    for name in ("index.html", "app.js", "style.css"):
        text = (APP_DIR / name).read_text(encoding="utf-8").lower()
        assert "http://" not in text and "https://" not in text and "cdn" not in text, name


def test_html_wires_all_ids_used_by_js():
    html = (APP_DIR / "index.html").read_text(encoding="utf-8")
    for id_ in ("inputSql", "outputSql", "pasteBtn", "formatBtn", "copyBtn", "clearBtn",
                "formatSelect", "indentSelect", "caseSelect", "balanceMsg"):
        assert f'id="{id_}"' in html, id_


@needs_node
def test_format_select_uppercase():
    out = call("formatSQL", "select id, name from users where active = 1 and age > 3 order by id")
    assert out == "SELECT\n  id,\n  name\nFROM users\nWHERE active = 1\n  AND age > 3\nORDER BY\n  id"


@needs_node
def test_identifiers_keep_case_and_indent_4():
    out = call("formatSQL", "select UserId from Users", {"indent": 4, "caseMode": "lower"})
    assert out == "select\n    UserId\nfrom Users"


@needs_node
def test_strings_and_comments_untouched():
    sql = "select 'from  x, where' as s /* select ( */ from t -- and (\nwhere a = 1"
    out = call("formatSQL", sql)
    assert "'from  x, where'" in out
    assert "/* select ( */" in out
    assert "-- and (" in out
    assert call("checkBalance", sql)["ok"] is True


@needs_node
def test_join_function_and_subquery():
    out = call("formatSQL", "select count(*) from a left join b on a.id=b.id where a.x in (select x from c)")
    assert "count(*)" in out
    assert "\nLEFT JOIN b ON a.id = b.id" in out
    assert "IN (\n  SELECT\n    x\n  FROM c\n)" in out


@needs_node
def test_insert():
    out = call("formatSQL", "insert into users (id, name) values (1, 'a')")
    assert out == "INSERT INTO users (id, name)\nVALUES (1, 'a')"


@needs_node
def test_update_delete():
    assert call("formatSQL", "update t set a=1, b=2 where id=3") == "UPDATE t\nSET\n  a = 1,\n  b = 2\nWHERE id = 3"
    assert call("formatSQL", "delete from t where id=3") == "DELETE FROM t\nWHERE id = 3"


@needs_node
def test_minify_single_line():
    out = call("minifySQL", "select  id,\n name\n from   users\n where a = 'x  y'")
    assert out == "select id, name from users where a = 'x  y'"


@needs_node
def test_minify_keeps_line_comment_terminated():
    out = call("minifySQL", "select 1 -- c\nfrom t")
    assert out == "select 1 -- c\nfrom t"


@needs_node
def test_check_balance():
    assert call("checkBalance", "select (1)")["ok"] is True
    assert call("checkBalance", "select (1")["ok"] is False
    assert call("checkBalance", "select 1)")["ok"] is False
    assert call("checkBalance", "select 'a")["ok"] is False
    assert call("checkBalance", "select ')' ")["ok"] is True
    assert call("checkBalance", "select 'it''s'")["ok"] is True
