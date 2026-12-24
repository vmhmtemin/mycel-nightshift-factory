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
    assert t["next_scheduled_council_istanbul"] == "2026-12-13 03:41"
    assert t["next_build_check_istanbul"] == "2026-12-13 03:13"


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
    assert [t for t, _, _ in hooks.load_hooks("council")] == ["a", "b"]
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
    cfg2 = {**CFG, "budget": {**CFG["budget"], "build_every_n_days": 2}}
    nb = council.next_build(cfg2, b, bl, now)
    assert nb["when_istanbul"] == "2026-12-14 03:13"            # bu gece değil, 2 gün sonra
    assert council.next_build(CFG, b, bl, now)["when_istanbul"] == "2026-12-13 03:13"  # her gün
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
    # 24 Ara: OpenRouter rolleri kaldırıldı; geri eklenirse ücretsiz günlük sınırı aşmamalı.
    per_day = sum(providers[p]["max_requests_per_run"] for p in used.values()) * CFG["budget"]["max_councils_per_day"]
    assert per_day <= 50                                        # ücretsiz anahtar: günde 50 istek


def test_every_role_provider_exists():
    for role, name in CFG["council"]["role_providers"].items():
        if not role.startswith("_"):
            assert name in CFG["providers"], role


def test_build_skip_is_logged_and_committed(tmp_path, monkeypatch):
    from core import cycle
    path = tmp_path / "log.jsonl"
    monkeypatch.setattr(log, "LOG_PATH", path)
    commits = []
    monkeypatch.setattr(cycle, "commit_state", lambda msg: commits.append(msg))
    assert cycle.skip("backlog boş") == 0
    assert log.tail(1, path)[0]["event"] == "build_skipped"
    assert commits and "atlandı" in commits[0]
    cycle.skip("dry-run", dry_run=True)
    assert len(commits) == 1                                    # dry-run commit atmaz


def test_council_skip_is_logged_and_committed(tmp_path, monkeypatch):
    path = tmp_path / "log.jsonl"
    monkeypatch.setattr(log, "LOG_PATH", path)
    commits = []
    monkeypatch.setattr(council, "commit_state", lambda msg: commits.append(msg))
    assert council.skip_council("Günlük council limiti doldu (8).") == 0
    assert log.tail(1, path)[0]["event"] == "council_skipped"
    assert len(commits) == 1


# --- ağ bekçisi ve dar ağ istisnası ---------------------------------------

def _probe(env, host):
    """Alt süreçte host'u çözümlemeyi dener; bekçi engellerse 'ENGEL' yazar."""
    import subprocess, sys
    code = ("import socket\ntry:\n    socket.getaddrinfo(%r, 443)\n    print('ACIK')\n"
            "except OSError as e:\n    print('ENGEL' if 'Mycel' in str(e) else 'DNS')") % host
    return subprocess.run([sys.executable, "-c", code], env=env,
                          capture_output=True, text=True).stdout.strip()


def test_netguard_blocks_unlisted_hosts():
    from core import sandbox
    env = sandbox.safe_env(net_allow=["api.github.com"])
    assert _probe(env, "evil.example.com") == "ENGEL"
    assert _probe(env, "api.github.com") in ("ACIK", "DNS")   # bekçi geçirir (DNS ortama bağlı)
    assert _probe(sandbox.safe_env(net_allow=[]), "api.github.com") == "ENGEL"


def test_network_grant_needs_config_permission():
    from core import sandbox
    cfg = {"hook_network": {"github-pulse-scout": ["api.github.com"]}}
    assert sandbox.network_grant(cfg, "github-pulse-scout", ["api.github.com"]) == ["api.github.com"]
    # İzni olmayan araç kendine izin veremez; izinli araç da listede olmayan adresi alamaz.
    assert sandbox.network_grant(cfg, "baska-arac", ["api.github.com"]) == []
    assert sandbox.network_grant(cfg, "github-pulse-scout", ["evil.example.com"]) == []
    assert [e["event"] for e in log.tail(2)] == ["network_denied", "network_denied"]


def test_hook_must_be_python(tmp_path, monkeypatch):
    from core import hooks
    t = tmp_path / "kabuk"; t.mkdir()
    (t / "hook.json").write_text('{"after": ["council"], "run": ["curl", "http://x"]}')
    monkeypatch.setattr(hooks, "TOOLS_DIR", tmp_path)
    assert hooks.load_hooks("council") == []
    assert log.tail(1)[0]["event"] == "hook_invalid"


def test_tests_run_without_network(tmp_path, monkeypatch):
    from core import builder
    tdir = tmp_path / "tools" / "x" / "tests"; tdir.mkdir(parents=True)
    (tdir / "test_net.py").write_text(
        "import socket, pytest\n"
        "def test_no_net():\n"
        "    with pytest.raises(OSError, match='Mycel'):\n"
        "        socket.getaddrinfo('api.github.com', 443)\n")
    monkeypatch.setattr(builder, "TOOLS_DIR", tmp_path / "tools")
    ok, out = builder.run_tests("x")
    assert ok, out
# --- harici zamanlayıcı -------------------------------------------------

def test_external_scheduler_counts_as_scheduled(monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("MYCEL_SCHEDULED", "true")
    assert council.trigger_kind() == "schedule"
    assert council.timing(CFG)["triggered_by"] == "planlı tur"
    monkeypatch.setenv("MYCEL_SCHEDULED", "false")
    assert council.timing(CFG)["triggered_by"] == "Mehmet elle başlattı"


def test_scheduled_duplicate_is_skipped(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    monkeypatch.setattr(council, "BOARD_DIR", tmp_path)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    recent = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    (tmp_path / f"{recent}.json").write_text("{}")
    assert "30 dakika" in council.event_without_news(CFG)
    (tmp_path / f"{recent}.json").unlink()
    (tmp_path / "20200101-0000.json").write_text("{}")
    assert council.event_without_news(CFG) is None



# --- fabrika: app hattı, JS testleri, karar hafızası ----------------------

def test_app_tests_run_with_node(tmp_path, monkeypatch):
    import shutil, pytest
    if not shutil.which("node"):
        pytest.skip("node yok")
    from core import builder
    t = tmp_path / "tools" / "sayac" / "tests"; t.mkdir(parents=True)
    (t.parent / "app").mkdir()
    (t.parent / "app" / "logic.js").write_text("export const ikiKat = (n) => n * 2;\n")
    (t / "logic.test.mjs").write_text(
        "import test from 'node:test'; import assert from 'node:assert';\n"
        "import { ikiKat } from '../app/logic.js';\n"
        "test('iki kat', () => assert.equal(ikiKat(3), 6));\n")
    monkeypatch.setattr(builder, "TOOLS_DIR", tmp_path / "tools")
    monkeypatch.setattr(builder, "node_test_cmd", lambda slug: (["node", "--test"], t.parent))
    ok, out = builder.run_tests("sayac")
    assert ok, out
    (t / "logic.test.mjs").write_text(
        "import test from 'node:test'; import assert from 'node:assert';\n"
        "test('bozuk', () => assert.equal(1, 2));\n")
    assert not builder.run_tests("sayac")[0]


def test_app_track_rules_reach_apprentice():
    from core import apprentice
    assert "logic.js" in apprentice.track_rules({"track": "app"})
    assert apprentice.track_rules({"track": "uzay"}) == "(yok)"


def test_council_blocks_remembered_rejections(monkeypatch):
    monkeypatch.setattr(council, "remembered_rejection",
                        lambda a: {"slug": "eski", "reason": "Mehmet iptal etti"} if a["slug"] == "x" else None)
    assert council.remembered_rejection({"slug": "x"})["slug"] == "eski"
    assert council.remembered_rejection({"slug": "y"}) is None


def test_empty_content_falls_back_to_reasoning(monkeypatch):
    from core import llm
    c = llm.ChatClient({"base_url": "x", "model": "m", "temperature": 0.1}, Budget(LIMITS, None) if False else None, name="test")
    c.key, c._model, c.json_mode = "k", "m", False
    monkeypatch.setattr(c, "_request", lambda path, body=None: {"choices": [
        {"finish_reason": "length", "message": {"content": None, "reasoning_content": 'düşündüm {"text": "x"}'}}]})
    assert "text" in c.chat("s", "u")
    assert log.tail(1)[0]["event"] == "empty_content"
