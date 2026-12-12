"""NVIDIA API istemcisi (OpenAI uyumlu uç nokta). Ucuz işler içindir: konsey konuşmaları.

Sadece standart kütüphane kullanır. Anahtar NVIDIA_API_KEY ortam değişkeninden gelir.

Model seçimi: NVIDIA'nın ücretsiz katalogu sık değişiyor. config'de "model": "auto" ise
istemci /models listesine bakar ve "prefer" listesinden hesapta açık olan ilk modeli seçer.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from core.budget import Budget


class NvidiaClient:
    def __init__(self, cfg: dict, budget: Budget):
        self.cfg = cfg
        self.budget = budget
        self.key = os.environ.get("NVIDIA_API_KEY", "")
        self._model: str | None = None
        # JSON modu: model çıktıyı geçerli JSON olarak vermeye zorlanır (destekliyorsa).
        self.json_mode = cfg.get("json_mode", True)

    @property
    def available(self) -> bool:
        return bool(self.key)

    def _request(self, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            self.cfg["base_url"].rstrip("/") + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
                "User-Agent": "mycel/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.load(resp)

    @property
    def model(self) -> str:
        """Kullanılacak model. 'auto' ise ilk çağrıda bir kez seçilir."""
        if self._model is None:
            self._model = self.cfg["model"]
            if self._model == "auto":
                try:
                    ids = [m["id"] for m in self._request("/models").get("data", [])]
                except Exception as e:
                    print(f"[mycel] model listesi alınamadı: {e}")
                    ids = []
                self._model = pick_model(ids, self.cfg.get("prefer", []))
            print(f"[mycel] NVIDIA modeli: {self._model}")
        return self._model

    def chat(self, system: str, user: str, temperature: float | None = None) -> str:
        """Tek bir sohbet isteği atar ve modelin cevabını metin olarak döndürür."""
        self.budget.spend_nvidia()
        body = {
            "model": self.model,
            "temperature": self.cfg["temperature"] if temperature is None else temperature,
            "max_tokens": self.cfg.get("max_tokens", 1200),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            data = self._request("/chat/completions", body)
        except urllib.error.HTTPError as e:
            # Model JSON modunu desteklemiyorsa bir daha denemeden kapat.
            if e.code != 400 or not self.json_mode:
                raise
            self.json_mode = False
            body.pop("response_format")
            data = self._request("/chat/completions", body)
        return data["choices"][0]["message"]["content"] or ""


def pick_model(available_ids: list[str], prefer: list[str]) -> str:
    """Tercih listesindeki parçalardan (örn. 'glm-5-3-flash') hesapta açık olan ilkini seçer.

    Liste alınamadıysa ilk tercihi aynen döndürür.
    """
    for wanted in prefer:
        for model_id in available_ids:
            if wanted in model_id:
                return model_id
    if available_ids and not prefer:
        return available_ids[0]
    return prefer[0] if prefer else (available_ids[0] if available_ids else "")


def extract_json(text: str):
    """Model cevabının içindeki JSON dizisini/nesnesini ayıklar.

    Düşünme bloklarını (<think>...</think>) atlar ve geçerli ilk JSON'u arar.
    """
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch in "[{":
            try:
                obj, _ = decoder.raw_decode(text[i:])
                return obj
            except json.JSONDecodeError:
                continue
    raise ValueError("Cevapta geçerli JSON yok.")
