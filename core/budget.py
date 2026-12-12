"""Bütçe bekçisi: Mycel'in kotayı yemesini engeller.

Günlük sayaçlar state/budget.json'da tutulur (konsey, otomatik yapım, elle yapım). Limit aşılırsa iş başlamaz.
NVIDIA istekleri her çalıştırma içinde sayılır.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from core.config import STATE_DIR, load_json, save_json

BUDGET_PATH = STATE_DIR / "budget.json"


class BudgetExceeded(RuntimeError):
    """Bir bütçe limiti aşıldığında fırlatılır."""


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Budget:
    def __init__(self, limits: dict, path: Path = BUDGET_PATH):
        self.limits = limits
        self.path = path
        self.state = load_json(path, {})
        if self.state.get("date") != _today():
            # Yeni gün: günlük sayaçlar sıfırlanır, son yapım tarihi korunur.
            self.state = {"date": _today(), "last_build": self.state.get("last_build")}
        self.nvidia_requests = 0

    def start(self, kind: str) -> None:
        """kind: 'council', 'build' veya 'manual_build'. Bugünkü hak varsa sayacı artırır.

        'manual_build' elle (workflow_dispatch) başlatılan yapımların ayrı sayacıdır;
        otomatik yapımın günlük hakkını ve build_every_n_days beklemesini etkilemez.
        """
        limit = self.limits[f"max_{kind}s_per_day"]
        used = self.state.get(kind, 0)
        if used >= limit:
            raise BudgetExceeded(f"Günlük {kind} limiti doldu ({limit}).")
        self.state[kind] = used + 1
        save_json(self.path, self.state)

    def build_due(self) -> bool:
        """Son yapımdan bu yana build_every_n_days gün geçti mi?"""
        last = self.state.get("last_build")
        if not last:
            return True
        return (date.fromisoformat(_today()) - date.fromisoformat(last)).days >= self.limits[
            "build_every_n_days"
        ]

    def mark_build(self) -> None:
        self.state["last_build"] = _today()
        save_json(self.path, self.state)

    def spend_nvidia(self) -> None:
        """Her NVIDIA isteğinden önce çağrılır."""
        if self.nvidia_requests >= self.limits["nvidia_max_requests_per_run"]:
            raise BudgetExceeded("Bu çalıştırmadaki NVIDIA istek limiti doldu.")
        self.nvidia_requests += 1
