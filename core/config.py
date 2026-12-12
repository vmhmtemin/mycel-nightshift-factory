"""Ayarları ve repo yollarını tek yerden yükler."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "mycel.json"
STATE_DIR = ROOT / "state"
TOOLS_DIR = ROOT / "tools"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def load_config(path: Path = CONFIG_PATH) -> dict:
    """config/mycel.json dosyasını okur."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_json(path: Path, default):
    """JSON dosyası yoksa veya boşsa varsayılan değeri döndürür."""
    if not path.exists() or path.stat().st_size == 0:
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data) -> None:
    """JSON'u okunabilir biçimde (girintili, UTF-8) yazar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
