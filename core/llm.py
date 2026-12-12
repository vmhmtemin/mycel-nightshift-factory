"""NVIDIA API istemcisi (OpenAI uyumlu uç nokta). Ucuz işler içindir: reflect, özet.

Sadece standart kütüphane kullanır. Anahtar NVIDIA_API_KEY ortam değişkeninden gelir.
"""

from __future__ import annotations

import json
import os
import urllib.request

from core.budget import Budget


class NvidiaClient:
    def __init__(self, cfg: dict, budget: Budget):
        self.cfg = cfg
        self.budget = budget
        self.key = os.environ.get("NVIDIA_API_KEY", "")

    @property
    def available(self) -> bool:
        return bool(self.key)

    def chat(self, system: str, user: str) -> str:
        """Tek bir sohbet isteği atar ve modelin cevabını metin olarak döndürür."""
        self.budget.spend_nvidia()
        body = json.dumps({
            "model": self.cfg["model"],
            "temperature": self.cfg["temperature"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }).encode()
        req = urllib.request.Request(
            self.cfg["base_url"].rstrip("/") + "/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
        return data["choices"][0]["message"]["content"]


def extract_json(text: str):
    """Model cevabının içindeki ilk JSON dizisini/nesnesini ayıklar."""
    start = min((i for i in (text.find("["), text.find("{")) if i != -1), default=-1)
    if start == -1:
        raise ValueError("Cevapta JSON yok.")
    closer = "]" if text[start] == "[" else "}"
    end = text.rfind(closer)
    return json.loads(text[start : end + 1])
