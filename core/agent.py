"""Agent döngüsü: roller Claude gibi çalışır, komut çalıştırır, çıktıyı görür, devam eder.

Altında mini-swe-agent (MIT) var: model her adımda tek bir bash komutu yazar, komut Docker
içinde çalışır, çıktısı modele döner. Model tool calling bilmek zorunda değil.

Koruma:
- Komutlar internetsiz (--network none), root olmayan kullanıcıyla, bellek ve süreç sınırlı
  bir konteynerde çalışır. Depo salt okunur bağlanır; sadece `writable` verilen klasör yazılabilir.
- Konteynere hiçbir ortam değişkeni (anahtar, token) geçmez; anahtar sadece bu süreçteki model
  çağrısında kullanılır. Gidişat (trajectory) diske yazılmaz.
- Her model çağrısı Budget.spend_agent() ile günlük agent hakkından düşer; konseyin NVIDIA
  payına dokunmaz.

mini-swe-agent sadece bu modül kullanıldığında yüklenir; çekirdek testleri ona ihtiyaç duymaz.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import time
from pathlib import Path

from core.budget import Budget, BudgetExceeded
from core.config import PROMPTS_DIR, ROOT
from core.llm import ChatClient

FINISH = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"

DEFAULTS = {
    "enabled": True,
    "image": "python:3.12-slim",
    "deps_dir": "/tmp/mycel-agent-deps",
    "prefer": ["minimax-m3.1-flash", "kimi-k3.1", "glm-5-3"],
    "temperature": 0.3,
    "max_tokens": 3000,
    "command_timeout": 60,
    "wall_time_seconds": 300,
}


def settings(cfg: dict) -> dict:
    return {**DEFAULTS, **cfg.get("agent", {})}


def unavailable_reason(cfg: dict) -> str | None:
    """Agent çalışamıyorsa nedenini döndürür, çalışabiliyorsa None."""
    a = settings(cfg)
    if not a["enabled"]:
        return "agent kapalı (config)"
    if importlib.util.find_spec("minisweagent") is None:
        return "mini-swe-agent kurulu değil"
    if not shutil.which("docker"):
        return "docker yok"
    if not os.environ.get(cfg["nvidia"].get("key_env", "NVIDIA_API_KEY")):
        return "NVIDIA_API_KEY yok"
    return None


def docker_args(a: dict, writable: Path | None) -> list[str]:
    """Konteynerin çalıştırma ayarları. Depo salt okunur, sadece kendi klasörü yazılabilir."""
    args = ["--rm", "--network", "none", "--memory", "1g", "--pids-limit", "256", "--cpus", "1",
            "--security-opt", "no-new-privileges", "--cap-drop", "ALL",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{ROOT}:/repo:ro"]
    deps = Path(a["deps_dir"])
    if deps.is_dir():
        args += ["-v", f"{deps}:/deps:ro"]
    if writable is not None:
        rel = writable.resolve().relative_to(ROOT.resolve())  # depo dışı klasör verilemez
        if not rel.parts or rel.parts[0] != "tools" or len(rel.parts) != 2:
            raise ValueError(f"agent sadece tools/<slug>/ klasörüne yazabilir, verilen: {rel}")
        writable.mkdir(parents=True, exist_ok=True)
        args += ["-v", f"{writable.resolve()}:/repo/{rel.as_posix()}:rw"]
    return args


def container_env() -> dict[str, str]:
    # Sadece bunlar. Anahtar, token ya da host ortamı geçmez.
    return {"HOME": "/tmp", "PYTHONPATH": "/deps", "PYTHONDONTWRITEBYTECODE": "1",
            "PAGER": "cat", "MANPAGER": "cat", "PIP_PROGRESS_BAR": "off", "TQDM_DISABLE": "1"}


def templates() -> dict:
    """mini-swe-agent'ın metin tabanlı şablonları, bitiş talimatı bizim formatımıza uyarlanmış."""
    import yaml
    from minisweagent.config import builtin_config_dir

    conf = yaml.safe_load((Path(builtin_config_dir) / "mini_textbased.yaml").read_text())
    agent_conf = conf["agent"]
    agent_conf.pop("mode", None)
    agent_conf["instance_template"] = re.sub(
        r"6\. Submit your changes.*?</important>",
        "6. When done, finish with exactly this command and nothing else before it:\n"
        f"   `echo {FINISH} && echo \"<your final note>\"`\n"
        "   <important>After this command, you cannot continue working on this task.</important>",
        agent_conf["instance_template"], flags=re.S)
    return conf


def pick_model(cfg: dict, budget: Budget) -> str:
    a = settings(cfg)
    return ChatClient({**cfg["nvidia"], "model": "auto", "prefer": a["prefer"]}, budget, "agent").model


def run(task: str, cfg: dict, budget: Budget, *, step_limit: int, writable: Path | None = None,
        wall_time: int | None = None) -> dict:
    """Bir görevi agent döngüsüyle çalıştırır.

    Dönen sözlük: status (Submitted, LimitsExceeded, TimeExceeded, budget, error...), note
    (agent'ın son notu), steps (model çağrısı), seconds, commands (çalıştırdığı komutlar).
    """
    from minisweagent.agents.default import DefaultAgent
    from minisweagent.environments.docker import DockerEnvironment
    from minisweagent.models.litellm_textbased_model import LitellmTextbasedModel

    a = settings(cfg)
    conf = templates()
    nvidia = cfg["nvidia"]
    model_id = pick_model(cfg, budget)
    model = LitellmTextbasedModel(
        model_name="openai/" + model_id,
        cost_tracking="ignore_errors",
        model_kwargs={**conf.get("model", {}).get("model_kwargs", {}),
                      "api_base": nvidia["base_url"],
                      "api_key": os.environ[nvidia.get("key_env", "NVIDIA_API_KEY")],
                      "temperature": a["temperature"], "max_tokens": a["max_tokens"]},
        **{k: v for k, v in conf.get("model", {}).items() if k != "model_kwargs"},
    )
    env = DockerEnvironment(image=a["image"], cwd="/repo", timeout=a["command_timeout"],
                            env=container_env(), run_args=docker_args(a, writable))

    gap = a.get("min_seconds_between_calls", 3)

    class BudgetedAgent(DefaultAgent):
        last_call = 0.0

        def query(self):
            if self.n_calls < step_limit:  # limit dolduysa super() çağrı yapmadan bitirir
                budget.spend_agent()  # her model çağrısı günlük agent hakkından düşer
                # NVIDIA dakika sınırına (429) takılmamak için çağrılar arasında kısa bekleme.
                wait = gap - (time.monotonic() - self.last_call)
                if wait > 0:
                    time.sleep(wait)
                self.last_call = time.monotonic()
                left = step_limit - self.n_calls
                if left in (3, 1):
                    # Notsuz kalmasın: bitişe yaklaşınca, son adımda bir kez daha uyar.
                    self.add_messages(self.model.format_message(role="user", content=(
                        f"UYARI: {left} adımın kaldı. " + (
                            "Bu SON adımın. Başka hiçbir şey yapma, şimdi tek komutla bitir: "
                            if left == 1 else "Toparla ve en geç bir sonraki adımda bitir: ")
                        + f"`echo {FINISH} && echo \"<notun>\"`")))
            return super().query()

    agent = BudgetedAgent(model, env, **{**conf["agent"], "step_limit": step_limit, "cost_limit": 0,
                                         "wall_time_limit_seconds": wall_time or a["wall_time_seconds"],
                                         "output_path": None})
    start = time.monotonic()
    try:
        result = agent.run(task)
        status, note = result.get("exit_status", "?"), result.get("submission", "")
    except BudgetExceeded as e:
        status, note = "budget", str(e)
    except Exception as e:  # model ya da docker hatası: çekirdek durmasın
        status, note = "error", f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        try:
            env.cleanup()
        except Exception:
            pass
    if not (note or "").strip():
        note = last_thought(agent.messages)
    return {"status": status, "note": (note or "").strip()[:3000], "steps": agent.n_calls,
            "model": model_id,
            "seconds": round(time.monotonic() - start, 1), "commands": commands(agent.messages)}


def last_thought(messages: list[dict]) -> str:
    """Agent bitirmeden durduysa son düşüncesi not yerine geçer."""
    for m in reversed(messages):
        if m.get("role") == "assistant" and m.get("content"):
            return "(bitirmeden durdu, son düşüncesi) " + m["content"].split("```")[0].strip()[-600:]
    return ""


def commands(messages: list[dict]) -> list[str]:
    out = []
    for m in messages:
        for act in (m.get("extra") or {}).get("actions", []) if m.get("role") == "assistant" else []:
            out.append(act.get("command", "")[:200])
    return out


def prompt(name: str, **fields) -> str:
    text = (PROMPTS_DIR / "agent" / f"{name}.md").read_text()
    for k, v in fields.items():
        text = text.replace("{" + k + "}", str(v))
    return text
