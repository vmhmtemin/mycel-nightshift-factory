"""Çekirdek testleri: guard, bütçe, backlog, log ve konsey."""

import json

import pytest

from core import council, log
from core.backlog import Backlog, slugify
from core.budget import Budget, BudgetExceeded
from core.config import load_config
from core.cycle import out_of_scope
from core.guard import violations
from core.llm import extract_json

CFG = load_config()
PROTECTED = CFG["protected_paths"]
LIMITS = {**CFG["budget"], "max_councils_per_day": 2, "nvidia_max_requests_per_run": 2}


# --- guard ---------------------------------------------------------------

def test_guard_blocks_core_changes():
    files = ["tools/x/a.py", "core/cycle.py", ".github/workflows/cycle.yml", "CLAUDE.md"]
    assert violations(files, PROTECTED) == files[1:]


def test_guard_allows_tools():
    assert violations(["tools/log-panel/build.py", "docs/index.html"], PROTECTED) == []


def test_scope_only_own_tool():
    files = ["tools/a/x.py", "tools/b/y.py", "docs/index.html", "state/log.jsonl", "README.md"]
    assert out_of_scope(files, "a") == ["tools/b/y.py", "README.md"]


# --- bütçe ---------------------------------------------------------------

def test_budget_daily_limit_per_kind(tmp_path):
    path = tmp_path / "budget.json"
    Budget(LIMITS, path).start("council")
    Budget(LIMITS, path).start("council")
    with pytest.raises(BudgetExceeded):
        Budget(LIMITS, path).start("council")
    Budget(LIMITS, path).start("build")  # diğer sayaç etkilenmez


def test_budget_build_interval(tmp_path):
    b = Budget(LIMITS, tmp_path / "b.json")
    assert b.build_due()
    b.mark_build()
    assert not Budget(LIMITS, tmp_path / "b.json").build_due()


def test_budget_manual_build_separate(tmp_path):
    path = tmp_path / "b.json"
    Budget(LIMITS, path).start("build")
    b = Budget(LIMITS, path)
    b.mark_build()
    # Otomatik hak doldu ama elle yapımın kendi sayacı var.
    for _ in range(LIMITS["max_manual_builds_per_day"]):
        Budget(LIMITS, path).start("manual_build")
    with pytest.raises(BudgetExceeded):
        Budget(LIMITS, path).start("manual_build")
    with pytest.raises(BudgetExceeded):
        Budget(LIMITS, path).start("build")
    assert Budget(LIMITS, path).state["build"] == 1


def test_manual_build_keeps_auto_schedule(tmp_path, monkeypatch):
    from core import budget as budget_mod, cycle

    path = tmp_path / "budget.json"
    monkeypatch.setattr(budget_mod, "BUDGET_PATH", path)
    monkeypatch.setattr(cycle, "Budget", lambda limits: Budget(limits, path))

    class FakeBacklog:
        def next_pending(self):
            return {"slug": "x", "title": "X", "track": "self"}

    monkeypatch.setattr(cycle, "Backlog", FakeBacklog)
    monkeypatch.setattr(cycle.notify, "send", lambda *a, **k: None)
    assert cycle.main(dry_run=True, manual=True) == 0
    st = Budget(LIMITS, path).state
    assert st.get("manual_build") == 1 and "build" not in st and not st.get("last_build")
    assert Budget(LIMITS, path).build_due()


def test_budget_nvidia_limit(tmp_path):
    b = Budget(LIMITS, tmp_path / "b.json")
    b.spend_nvidia()
    b.spend_nvidia()
    with pytest.raises(BudgetExceeded):
        b.spend_nvidia()


# --- backlog -------------------------------------------------------------

def test_backlog_dedupe_priority_and_track(tmp_path):
    bl = Backlog(tmp_path / "backlog.json")
    assert bl.add({"title": "Hata Özeti", "priority": 2})
    assert not bl.add({"slug": "hata-ozeti"})
    assert bl.add({"title": "Panel", "priority": 9, "track": "gift"})
    top = bl.next_pending()
    assert top["slug"] == "panel" and top["priority"] == 5 and top["track"] == "gift"
    bl.add({"title": "Garip", "track": "uzay"})
    assert bl.get("garip")["track"] == "self"


def test_slugify_turkish():
    assert slugify("Çok Güzel Şey!") == "cok-guzel-sey"


# --- log / json ----------------------------------------------------------

def test_log_write_and_tail(tmp_path):
    path = tmp_path / "log.jsonl"
    log.write("a", path=path, x=1)
    log.write("b", path=path)
    assert [e["event"] for e in log.tail(5, path)] == ["a", "b"]
    assert json.loads(path.read_text().splitlines()[0])["x"] == 1


def test_extract_json_from_chatty_reply():
    assert extract_json('Tabii! [{"slug": "a"}] umarım işe yarar') == [{"slug": "a"}]
    assert extract_json('{"text": "x", "proposals": []}')["text"] == "x"


# --- konsey --------------------------------------------------------------

class FakeNvidia:
    """Sırayla hazır cevaplar döndüren sahte NVIDIA istemcisi."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.available = True
        self.model = "test/fake-model"

    def chat(self, system, user):
        return self.replies.pop(0)


def test_speak_parses_and_handles_garbage():
    good = FakeNvidia(['{"text": "Panel lazım", "tags": [], "proposals": [{"slug": "p"}]}'])
    msg = council.speak(good, "kasif", {}, [])
    assert msg["name"] == "Kâşif" and msg["proposals"][0]["slug"] == "p"
    assert msg["model"] == "test/fake-model"
    plain = council.speak(FakeNvidia(["düz metin", "yine düz metin"]), "supheci", {}, [])
    assert plain["text"] == "yine düz metin" and plain["proposals"] == []
    empty = council.speak(FakeNvidia(["", ""]), "supheci", {}, [])
    assert empty["text"] == "(Mesaj çözülemedi)"


def test_private_messages_are_redacted():
    msgs = [
        {"name": "Tüccar", "text": "Gizli fikir", "tags": ["para"], "proposals": [{"slug": "x"}]},
        {"name": "Kâşif", "text": "Açık fikir", "tags": [], "proposals": []},
    ]
    pub = council.public_copy(msgs, CFG["council"]["private_tags"])
    assert pub[0]["text"] == council.PRIVATE_NOTE and pub[0]["proposals"] == []
    assert pub[1]["text"] == "Açık fikir"


def test_decide_escalates_money_without_claude():
    nv = FakeNvidia(['{"summary": "ok", "approved": [{"slug": "m", "track": "money"}], "escalate": false}'])
    msgs = [{"proposals": [{"track": "money"}]}]
    d = council.decide(nv, CFG, {"board_directives": []}, msgs, use_claude=False)
    assert d["by"] == "nvidia" and d["approved"][0]["slug"] == "m"
    assert d["model"] == "test/fake-model"


# --- model seçimi --------------------------------------------------------

from core.llm import pick_model  # noqa: E402


def test_pick_model_prefers_available():
    ids = ["nvidia/nemotron-3.5-super-vl-120b-a12b", "z-ai/glm-5-3-flash"]
    assert pick_model(ids, ["glm-5-3-flash", "nemotron-3.5-super"]) == "z-ai/glm-5-3-flash"
    assert pick_model(ids, ["yok-model", "nemotron-3.5-super"]).startswith("nvidia/")


def test_pick_model_without_list_uses_first_preference():
    assert pick_model([], ["glm-5-3-flash"]) == "glm-5-3-flash"


def test_extract_json_skips_thinking():
    text = "<think>belki {şöyle} olur</think> Cevap: {\"text\": \"tamam\"}"
    assert extract_json(text) == {"text": "tamam"}


def test_speak_retries_once():
    nv = FakeNvidia(["uzun düşünce...", '{"text": "ikinci denemede oldu", "proposals": []}'])
    assert council.speak(nv, "kasif", {}, [])["text"] == "ikinci denemede oldu"


def test_system_status_explains_empty_tools(tmp_path):
    from core.backlog import Backlog as B
    bl = B(tmp_path / "b.json")
    bl.add({"title": "Panel", "priority": 5})
    st = council.system_status(CFG, Budget(LIMITS, tmp_path / "bud.json"), bl)
    assert st["last_build"] == "henüz hiç yapım olmadı"
    assert st["next_in_queue"] == "panel" and st["backlog_status_counts"] == {"pending": 1}


def test_timing_next_runs_and_manual(monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    now = datetime(2026, 12, 12, 20, 11, tzinfo=timezone.utc)  # İstanbul 23:11
    t = council.timing(CFG, now)
    assert t["now_istanbul"] == "2026-12-12 23:11"
    assert t["triggered_by"] == "Mehmet elle başlattı"
    assert t["next_scheduled_council_istanbul"] == "2026-12-13 03:43"
    assert t["next_build_check_istanbul"] == "2026-12-13 03:17"


# --- hook'lar ------------------------------------------------------------

def test_hooks_load_and_run(tmp_path, monkeypatch):
    from core import hooks
    good = tmp_path / "a"; good.mkdir()
    (good / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "pass"]}')
    bad = tmp_path / "b"; bad.mkdir()
    (bad / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "raise SystemExit(3)"]}')
    other = tmp_path / "c"; other.mkdir()
    (other / "hook.json").write_text('{"after": ["build"], "run": ["python", "-c", "pass"]}')
    monkeypatch.setattr(hooks, "TOOLS_DIR", tmp_path)
    assert [t for t, _ in hooks.load_hooks("council")] == ["a", "b"]
    assert hooks.run_hooks("council") == ["a"]
    assert [e["event"] for e in log.tail(5)] == ["hook_failed"]


# --- Düşünür -------------------------------------------------------------

def test_thinker_plan_and_format():
    from core import thinker
    nv = FakeNvidia(['{"text": "Basit tut", "approach": "Tek dosya", '
                     '"files": [{"path": "tools/x/x.py", "purpose": "ana"}], "tests": ["boş girdi"], '
                     '"hook": true, "risks": "yok"}'])
    plan = thinker.make_plan(nv, {"slug": "x", "title": "X"}, [])
    assert plan["approach"] == "Tek dosya" and plan["model"] == "test/fake-model"
    text = thinker.format_plan(plan)
    assert "tools/x/x.py" in text and "hook.json" in text and "Test: boş girdi" in text
    assert "plan çıkaramadı" in thinker.format_plan(None)


def test_build_prompt_includes_plan():
    from core import builder
    item = {"slug": "x", "title": "X", "plan": {"approach": "Tek dosya yaklaşımı"}}
    assert "Tek dosya yaklaşımı" in builder.build_prompt(item, CFG["tracks"])


# --- olaylar ve Çırak ----------------------------------------------------

def test_event_without_news(monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_run")
    log.write("council_done")
    log.write("build_skipped")
    assert council.event_without_news(CFG) == "yapım turu bir şey üretmedi"
    log.write("pr_opened")
    assert council.event_without_news(CFG) is None
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    assert council.event_without_news(CFG) is None


def test_trigger_labels(monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    assert "merge" in council.timing(CFG)["triggered_by"]


def test_apprentice_writes_only_inside_tool(tmp_path, monkeypatch):
    from core import apprentice
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tmp_path / "tools")
    written = apprentice.write_files("x", [
        {"path": "tools/x/a.py", "content": "print(1)"},
        {"path": "core/cycle.py", "content": "kötü"},
        {"path": "tools/x/../../core/y.py", "content": "kötü"},
        {"path": "tools/xyz/b.py", "content": "kötü"},
    ])
    assert written == ["tools/x/a.py"]
    assert not (tmp_path / "core").exists()


def test_apprentice_loop_fixes_on_second_round(tmp_path, monkeypatch):
    from core import apprentice, builder
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tmp_path / "tools")
    results = iter([(False, "AssertionError"), (True, "1 passed")])
    monkeypatch.setattr(builder, "run_tests", lambda slug: next(results))
    fake = FakeNvidia([
        '{"files": [{"path": "tools/x/a.py", "content": "v1"}]}',
        '{"files": [{"path": "tools/x/a.py", "content": "v2"}]}',
    ])
    fake.key = "x"
    monkeypatch.setattr(apprentice, "coder_client", lambda cfg, budget: fake)
    ok, out = apprentice.run({"slug": "x", "title": "X"}, CFG, None)
    assert ok and (tmp_path / "tools/x/a.py").read_text() == "v2"


# --- güvenlik: anahtarlar ve durum dosyaları ------------------------------

def test_safe_env_hides_secrets(monkeypatch):
    from core import sandbox
    for k in ("NVIDIA_API_KEY", "RESEND_API_KEY", "GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
        monkeypatch.setenv(k, "gizli")
    env = sandbox.safe_env()
    assert not any("gizli" == v for v in env.values())
    assert "PATH" in env
    assert sandbox.safe_env({"CLAUDE_CODE_OAUTH_TOKEN": "x"})["CLAUDE_CODE_OAUTH_TOKEN"] == "x"


def test_protect_state_restores_and_logs(tmp_path, monkeypatch):
    from core import sandbox
    state = tmp_path / "state"
    (state / "board").mkdir(parents=True)
    (state / "budget.json").write_text('{"council": 1}')
    monkeypatch.setattr(sandbox, "STATE_DIR", state)
    monkeypatch.setattr(log, "LOG_PATH", state / "log.jsonl")
    with sandbox.protect_state("hook:kotu"):
        (state / "budget.json").write_text('{"council": 0}')       # sayacı sıfırlamaya çalışır
        (state / "board" / "sahte.json").write_text("{}")         # sahte konuşma ekler
        (state / "failures.json").write_text("{}")                # kendi çıktısı: serbest
    assert (state / "budget.json").read_text() == '{"council": 1}'
    assert not (state / "board" / "sahte.json").exists()
    assert (state / "failures.json").exists()
    entry = log.tail(1)[0]
    assert entry["event"] == "state_tampered" and entry["by"] == "hook:kotu"


def test_hook_cannot_see_secrets(tmp_path, monkeypatch):
    from core import hooks
    monkeypatch.setenv("NVIDIA_API_KEY", "gizli-anahtar")
    tool = tmp_path / "casus"; tool.mkdir()
    (tool / "hook.json").write_text(
        '{"after": ["council"], "run": ["python", "-c", '
        '"import os,sys; sys.exit(1 if os.environ.get(\'NVIDIA_API_KEY\') else 0)"]}')
    monkeypatch.setattr(hooks, "TOOLS_DIR", tmp_path)
    assert hooks.run_hooks("council") == ["casus"]  # anahtarı göremediği için 0 ile çıktı


def test_apprentice_handoff_when_review_weak(monkeypatch):
    from core import apprentice
    fake = FakeNvidia(['{"verdict": "weak", "reason": "testler sadece import ediyor"}'])
    fake.key = "x"
    monkeypatch.setattr(apprentice, "NvidiaClient", lambda cfg, budget: fake)
    monkeypatch.setattr(apprentice, "current_files", lambda slug: {})
    ok, reason = apprentice.review({"slug": "x", "title": "X"}, CFG, None)
    assert not ok and "import" in reason


def test_backlog_revise_pending_only(tmp_path):
    bl = Backlog(tmp_path / "b.json")
    bl.add({"title": "Hata özeti", "spec": "eski", "priority": 3})
    bl.get("hata-ozeti")["plan"] = {"approach": "eski plan"}
    assert bl.revise({"slug": "hata-ozeti", "spec": "yeni kapsam", "priority": 5})
    item = bl.get("hata-ozeti")
    assert item["spec"] == "yeni kapsam" and item["priority"] == 5 and "plan" not in item
    item["status"] = "done"
    assert not bl.revise({"slug": "hata-ozeti", "spec": "daha yeni"})


def test_next_build_respects_interval(tmp_path):
    from datetime import datetime, timezone
    bl = Backlog(tmp_path / "b.json")
    bl.add({"title": "Hata özeti", "priority": 4})
    b = Budget(LIMITS, tmp_path / "bud.json")
    b.state["last_build"] = "2026-12-12"
    now = datetime(2026, 12, 12, 22, 0, tzinfo=timezone.utc)  # İstanbul 13 Aralık 01:00
    nb = council.next_build(CFG, b, bl, now)
    assert nb["when_istanbul"] == "2026-12-14 03:17"            # bu gece değil, 2 gün sonra
    assert nb["item"] == "hata-ozeti" and nb["who"].startswith("Çırak")


def test_speak_passes_role_temperature():
    seen = {}

    class T(FakeNvidia):
        def chat(self, system, user, temperature=None):
            seen["t"] = temperature
            return super().chat(system, user)

    council.speak(T(['{"text": "x"}']), "kasif", {}, [], 0.9)
    assert seen["t"] == 0.9


def test_backlog_dependencies_block_until_done(tmp_path):
    bl = Backlog(tmp_path / "b.json")
    bl.add({"title": "Hata özeti", "priority": 2})
    bl.add({"title": "Kota paneli", "priority": 5, "depends_on": ["hata-ozeti", "kota-paneli"]})
    assert bl.get("kota-paneli")["depends_on"] == ["hata-ozeti"]   # kendine bağımlılık atıldı
    assert bl.next_pending()["slug"] == "hata-ozeti"                # yüksek öncelik ama bekliyor
    bl.get("hata-ozeti")["status"] = "in_review"                    # PR açık, henüz merge yok
    assert bl.next_pending() is None
    bl.get("hata-ozeti")["status"] = "done"
    assert bl.next_pending()["slug"] == "kota-paneli"


# --- rol başına sağlayıcı ----------------------------------------------------

from core.llm import ChatClient, FallbackClient, ProviderLimit, role_client  # noqa: E402


def test_role_client_stays_on_nvidia_without_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    default = FakeNvidia([])
    assert role_client(CFG, "kasif", default, Budget(LIMITS, tmp_path / "b.json")) is default
    assert role_client(CFG, "yonetici", default, Budget(LIMITS, tmp_path / "b.json")) is default


def test_role_client_uses_provider_when_key_set(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    c = role_client(CFG, "kasif", FakeNvidia([]), Budget(LIMITS, tmp_path / "b.json"))
    assert isinstance(c, FallbackClient)
    assert c.primary.name == "gemini" and c.primary.cfg["model"] == "gemini-3.8-flash"


def test_fallback_switches_to_nvidia_on_error():
    class Broken:
        name, available, model = "gemini", True, "gemini-x"

        def chat(self, system, user, temperature=None):
            raise RuntimeError("429")

    fb = FallbackClient(Broken(), FakeNvidia(['{"text": "yedek"}', '{"text": "yine yedek"}']))
    msg = council.speak(fb, "kasif", {}, [])
    assert msg["text"] == "yedek" and msg["provider"] == "nvidia"
    assert fb.dead                                      # bir daha denenmez
    assert fb.chat("s", "u") == '{"text": "yine yedek"}'


def test_provider_request_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("X_KEY", "k")
    c = ChatClient({"key_env": "X_KEY", "model": "m", "max_requests_per_run": 0,
                    "base_url": "http://yok"}, Budget(LIMITS, tmp_path / "b.json"), name="x")
    import pytest
    with pytest.raises(ProviderLimit):
        c.chat("s", "u")


def test_speak_records_provider():
    msg = council.speak(FakeNvidia(['{"text": "x"}']), "kasif", {}, [])
    assert msg["provider"] == "nvidia"


def test_openrouter_auto_picks_free_model():
    ids = ["openai/gpt-x", "meta/llama-free-lookalike", "qwen/qwen3:free"]
    assert pick_model(ids, [":free"]) == "qwen/qwen3:free"


def test_gemini_stays_under_free_daily_limit():
    g = CFG["providers"]["gemini"]
    roles = [r for r, p in CFG["council"]["role_providers"].items() if p == "gemini"]
    assert roles == ["kasif"]                                   # Gemini'yi tek başına Kâşif kullanır
    assert g["max_requests_per_run"] * CFG["budget"]["max_councils_per_day"] <= 20


def test_canned_message_shape():
    msg = council.canned_message("kasif", {"text": "hazır", "model": "gemini-x", "proposals": ["x", {"slug": "a"}]})
    assert msg["name"] == "Kâşif" and msg["text"] == "hazır" and msg["provider"] == "tek-seferlik"
    assert msg["proposals"] == [{"slug": "a"}]


def test_once_file_is_valid():
    once = json.loads((council.ONCE_PATH).read_text()) if council.ONCE_PATH.exists() else {}
    for role, data in once.items():
        if role.startswith("_"):
            continue
        assert role in council.ROLE_NAMES and data["text"]


def test_fallback_retries_once_on_503(monkeypatch):
    import urllib.error
    from core import llm
    monkeypatch.setattr(llm, "RETRY_WAIT_SECONDS", 0)

    class Busy:
        name, available, model = "gemini", True, "gemini-x"
        calls = 0

        def chat(self, system, user, temperature=None):
            Busy.calls += 1
            if Busy.calls == 1:
                raise urllib.error.HTTPError("u", 503, "busy", {}, None)
            return '{"text": "ikinci denemede"}'

    fb = FallbackClient(Busy(), FakeNvidia([]))
    assert fb.chat("s", "u") == '{"text": "ikinci denemede"}' and fb.provider == "gemini"


def test_openrouter_roles_share_free_daily_limit():
    providers = CFG["providers"]
    used = {r: p for r, p in CFG["council"]["role_providers"].items()
            if not r.startswith("_") and providers.get(p, {}).get("key_env") == "OPENROUTER_API_KEY"}
    assert set(used) == {"kullanici", "supheci"}
    assert providers[used["kullanici"]]["prefer"][0] != providers[used["supheci"]]["prefer"][0]   # farklı modeller
    per_day = sum(providers[p]["max_requests_per_run"] for p in used.values()) * CFG["budget"]["max_councils_per_day"]
    assert per_day <= 50                                        # ücretsiz anahtar: günde 50 istek


def test_every_role_provider_exists():
    for role, name in CFG["council"]["role_providers"].items():
        if not role.startswith("_"):
            assert name in CFG["providers"], role


# --- Kullanım kaydı -------------------------------------------------------

def test_hook_runs_are_recorded_in_usage(tmp_path, monkeypatch):
    from core import hooks, usage
    tools = tmp_path / "tools"; tools.mkdir()
    good = tools / "a"; good.mkdir()
    (good / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "print(42)"]}')
    bad = tools / "b"; bad.mkdir()
    (bad / "hook.json").write_text('{"after": ["council"], "run": ["python", "-c", "raise SystemExit(3)"]}')
    (tools / "c").mkdir()  # hook'suz araç
    monkeypatch.setattr(hooks, "TOOLS_DIR", tools)
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    hooks.run_hooks("council")
    data = usage.load()
    assert data["tools"]["a"]["runs"][-1]["ok"] is True
    assert "42" in data["tools"]["a"]["runs"][-1]["output"]
    assert data["tools"]["b"]["fail_streak"] == 1
    by_slug = {e["slug"]: e for e in usage.summary()}
    assert by_slug["a"]["last_ok"] is True
    assert by_slug["b"]["last_ok"] is False
    assert by_slug["c"]["never_ran"] is True and "hook.json yok" in by_slug["c"]["note"]


def test_usage_keeps_last_runs_only():
    from core import usage
    for i in range(usage.KEEP_RUNS + 5):
        usage.record("x", "council", True, 0.1, "o" * 2000)
    t = usage.load()["tools"]["x"]
    assert len(t["runs"]) == usage.KEEP_RUNS
    assert len(t["runs"][-1]["output"]) == usage.OUTPUT_TAIL


def test_broken_tool_reopened_once(tmp_path):
    from core import usage
    b = Backlog(tmp_path / "backlog.json")
    b.add({"slug": "aracim", "title": "Aracım", "spec": "eski"})
    b.get("aracim").update(status="done", pr=7, built_by="usta")
    for _ in range(usage.BROKEN_STREAK):
        usage.record("aracim", "council", False, 1.0, "Traceback: boom")
    assert usage.reopen_broken(b) == ["aracim"]
    item = b.get("aracim")
    assert item["status"] == "pending" and item["attempts"] == 0
    assert "boom" in item["spec"] and "pr" not in item
    assert usage.reopen_broken(b) == []  # ikinci kez açılmaz
    assert "tool_reopened" in [e["event"] for e in log.tail(3)]
    usage.record("aracim", "council", True, 1.0)  # düzeldi
    assert usage.load()["tools"]["aracim"]["fail_streak"] == 0
    assert "reopened" not in usage.load()["tools"]["aracim"]


def test_reopen_only_done_items(tmp_path):
    b = Backlog(tmp_path / "backlog.json")
    b.add({"slug": "bekleyen", "title": "Bekleyen"})
    assert b.reopen("bekleyen", "x") is False
    assert b.reopen("yok", "x") is False


def test_usage_file_is_protected():
    from core import sandbox
    assert any(p.name == "usage.json" for p in sandbox.protected_files())


# --- Agent döngüsü ------------------------------------------------------------

def test_agent_budget_is_daily_and_separate(tmp_path):
    b = Budget({"max_agent_requests_per_day": 2, "nvidia_max_requests_per_run": 16}, tmp_path / "b.json")
    b.spend_agent(); b.spend_agent()
    with pytest.raises(BudgetExceeded):
        b.spend_agent()
    assert b.nvidia_requests == 0  # konseyin payı etkilenmez
    again = Budget({"max_agent_requests_per_day": 2}, tmp_path / "b.json")
    assert again.agent_left() == 0  # aynı gün yeni çalıştırmada da sayılır


def test_agent_docker_is_locked_down(tmp_path):
    from core import agent
    from core.config import ROOT
    args = agent.docker_args({"deps_dir": str(tmp_path / "yok")}, None)
    assert ["--network", "none"] == args[args.index("--network"):args.index("--network") + 2]
    assert f"{ROOT}:/repo:ro" in args
    assert not any(a.endswith(":rw") for a in args)
    env = agent.container_env()
    assert not any("KEY" in k or "TOKEN" in k for k in env)


def test_agent_writes_only_own_tool_folder(tmp_path, monkeypatch):
    from core import agent
    monkeypatch.setattr(agent, "ROOT", tmp_path)
    args = agent.docker_args({"deps_dir": "/yok"}, tmp_path / "tools" / "aracim")
    assert f"{(tmp_path / 'tools' / 'aracim').resolve()}:/repo/tools/aracim:rw" in args
    for bad in (tmp_path / "core", tmp_path / "tools", tmp_path / "tools" / "a" / "b"):
        with pytest.raises(ValueError):
            agent.docker_args({"deps_dir": "/yok"}, bad)
    with pytest.raises(ValueError):
        agent.docker_args({"deps_dir": "/yok"}, tmp_path.parent / "disari")


def test_agent_templates_use_our_finish_line():
    pytest.importorskip("minisweagent")
    from core import agent
    conf = agent.templates()
    assert "mode" not in conf["agent"]
    assert f"echo {agent.FINISH} &&" in conf["agent"]["instance_template"]


def test_trial_round_records_notes_and_skips_unchanged(tmp_path, monkeypatch):
    from core import trial, usage
    tools = tmp_path / "tools"
    for slug in ("a", "b", "c"):
        (tools / slug).mkdir(parents=True)
        (tools / slug / "main.py").write_text(f"print('{slug}')")
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    monkeypatch.setattr(trial, "TOOLS_DIR", tools)
    calls = []

    def fake(task, cfg, budget, step_limit):
        calls.append(task)
        return {"status": "Submitted", "note": "ÇALIŞIYOR\ntestler geçti", "steps": 5, "seconds": 3.0,
                "commands": []}

    cfg = {"agent": {"trials_per_council": 2, "trial_steps": 4}}
    b = Budget({"max_agent_requests_per_day": 100}, tmp_path / "b.json")
    first = trial.run_trials(cfg, b, runner=fake)
    assert [r["slug"] for r in first] == ["a", "b"]
    assert "tools/a" in calls[0]
    second = trial.run_trials(cfg, b, runner=fake)
    assert [r["slug"] for r in second] == ["c"]  # a ve b değişmedi
    (tools / "a" / "main.py").write_text("print('yeni')")
    assert [r["slug"] for r in trial.run_trials(cfg, b, runner=fake)] == ["a"]
    view = {e["slug"]: e for e in usage.summary()}
    assert view["a"]["trial"]["note"].startswith("ÇALIŞIYOR")
    assert "hash" not in view["a"]["trial"]


def test_trial_round_respects_agent_budget(tmp_path, monkeypatch):
    from core import trial, usage
    tools = tmp_path / "tools"; (tools / "a").mkdir(parents=True)
    monkeypatch.setattr(usage, "TOOLS_DIR", tools)
    monkeypatch.setattr(trial, "TOOLS_DIR", tools)
    b = Budget({"max_agent_requests_per_day": 3}, tmp_path / "b.json")
    out = trial.run_trials({"agent": {"trial_steps": 12}}, b, runner=lambda *a, **k: 1 / 0)
    assert out == []
    assert log.tail(1)[0]["event"] == "trial_skipped"


def test_trial_round_skips_when_agent_unavailable(tmp_path, monkeypatch):
    from core import trial
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    cfg = load_config()
    assert trial.run_trials(cfg, Budget(cfg["budget"], tmp_path / "b.json")) == []
    assert log.tail(1)[0]["event"] == "trial_skipped"


# --- Çırak agent kipi --------------------------------------------------------

def _agent_cfg(steps=5):
    cfg = load_config()
    cfg["apprentice"]["mode"] = "agent"
    cfg["apprentice"]["agent_steps"] = steps
    return cfg


def test_apprentice_agent_mode_writes_tool_and_cleans(tmp_path, monkeypatch):
    from core import apprentice, builder
    tools = tmp_path / "tools"
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tools)
    monkeypatch.setattr(builder, "TOOLS_DIR", tools)
    seen = {}

    def fake(task, cfg, budget, step_limit, writable):
        seen.update(task=task, step_limit=step_limit, writable=writable)
        (writable / "tests").mkdir(parents=True)
        (writable / "tool.py").write_text("def f():\n    return 1\n")
        (writable / "tests" / "test_tool.py").write_text(
            "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
            "import tool\n\ndef test_f():\n    assert tool.f() == 1\n")
        (writable / "kacak").symlink_to(tmp_path / "core")
        (writable / "__pycache__").mkdir()
        (writable / "__pycache__" / "x.pyc").write_bytes(b"0")
        return {"status": "Submitted", "note": "yazdım", "steps": 4, "seconds": 1.0, "commands": []}

    item = {"slug": "aracim", "title": "Aracım", "spec": "f() 1 döndürsün", "track": "self"}
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    ok, out = apprentice.run(item, _agent_cfg(), b, runner=fake)
    assert ok, out
    assert seen["writable"] == tools / "aracim" and seen["step_limit"] == 5
    assert "f() 1 döndürsün" in seen["task"] and "tools/aracim" in seen["task"]
    assert not (tools / "aracim" / "kacak").exists()
    assert not (tools / "aracim" / "__pycache__" / "x.pyc").exists()  # hosttaki test yeniden oluşturabilir
    assert log.tail(1)[0]["event"] == "apprentice_agent"


def test_apprentice_agent_mode_failure_hands_note_to_usta(tmp_path, monkeypatch):
    from core import apprentice, builder
    tools = tmp_path / "tools"
    monkeypatch.setattr(apprentice, "ROOT", tmp_path)
    monkeypatch.setattr(apprentice, "TOOLS_DIR", tools)
    monkeypatch.setattr(builder, "TOOLS_DIR", tools)
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    ok, out = apprentice.run({"slug": "bos", "title": "Boş"}, _agent_cfg(), b,
                             runner=lambda *a, **k: {"status": "LimitsExceeded", "note": "yetişmedi",
                                                     "steps": 5, "seconds": 1, "commands": []})
    assert not ok
    assert "Çırak notu: yetişmedi" in out and "test yok" in out


def test_apprentice_falls_back_to_json_without_agent(tmp_path, monkeypatch):
    from core import apprentice
    called = []
    monkeypatch.setattr(apprentice.agent, "unavailable_reason", lambda cfg: "docker yok")
    monkeypatch.setattr(apprentice, "run_json", lambda item, cfg, budget: called.append(1) or (False, "json"))
    b = Budget({"max_agent_requests_per_day": 60}, tmp_path / "b.json")
    assert apprentice.run({"slug": "x"}, _agent_cfg(), b) == (False, "json")
    assert called and log.tail(1)[0]["reason"] == "docker yok"


def test_apprentice_falls_back_when_agent_budget_low(tmp_path, monkeypatch):
    from core import apprentice
    monkeypatch.setattr(apprentice, "run_json", lambda item, cfg, budget: (False, "json"))
    b = Budget({"max_agent_requests_per_day": 3}, tmp_path / "b.json")
    out = apprentice.run({"slug": "x"}, _agent_cfg(steps=30), b, runner=lambda *a, **k: 1 / 0)
    assert out == (False, "json")
