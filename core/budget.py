"""Bütçe bekçisi: döngünün kotayı yemesini engeller.

Günlük döngü sayısını state/budget.json'da tutar. Limit aşılırsa döngü başlamaz.
NVIDIA istekleri döngü içinde sayılır, limitte RuntimeError fırlatılır.
"""

from __future__ import annotations

from datetime import datetime, timezone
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
        self.state = load_json(path, {"date": _today(), "cycles": 0})
        if self.state.get("date") != _today():
            self.state = {"date": _today(), "cycles": 0}
        self.nvidia_requests = 0

    def start_cycle(self) -> None:
        """Bugünkü döngü hakkı varsa sayacı artırır, yoksa durdurur."""
        if self.state["cycles"] >= self.limits["max_cycles_per_day"]:
            raise BudgetExceeded(
                f"Günlük döngü limiti doldu ({self.limits['max_cycles_per_day']})."
            )
        self.state["cycles"] += 1
        save_json(self.path, self.state)

    def spend_nvidia(self) -> None:
        """Her NVIDIA isteğinden önce çağrılır."""
        if self.nvidia_requests >= self.limits["nvidia_max_requests_per_cycle"]:
            raise BudgetExceeded("Bu döngüdeki NVIDIA istek limiti doldu.")
        self.nvidia_requests += 1
