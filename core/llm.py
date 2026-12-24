"""OpenAI uyumlu sohbet istemcisi. Ucuz işler içindir: konsey konuşmaları.

Sadece standart kütüphane kullanır. Varsayılan sağlayıcı NVIDIA (anahtar NVIDIA_API_KEY).
Aynı istemci config'deki "providers" bölümüyle başka ücretsiz sağlayıcılara da bağlanır
(Gemini, Groq, Cerebras, OpenRouter); anahtarın adı her sağlayıcının "key_env" alanında.

Model seçimi: ücretsiz kataloglar sık değişiyor. config'de "model": "auto" ise
istemci /models listesine bakar ve "prefer" listesinden hesapta açık olan ilk modeli seçer.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from core import log
from core.budget import Budget, BudgetExceeded


class ProviderLimit(Exception):
    """Bir sağlayıcının bu çalıştırmadaki istek hakkı doldu."""


class ChatClient:
    def __init__(self, cfg: dict, budget: Budget, name: str = "nvidia"):
        self.cfg = cfg
        self.budget = budget
        self.name = name
        self.key = os.environ.get(cfg.get("key_env", "NVIDIA_API_KEY"), "")
        self.requests = 0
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
            print(f"[mycel] {self.name} modeli: {self._model}")
        return self._model

    def chat(self, system: str, user: str, temperature: float | None = None) -> str:
        """Tek bir sohbet isteği atar ve modelin cevabını metin olarak döndürür."""
        if self.name == "nvidia":
            self.budget.spend_nvidia()
        else:
            limit = self.cfg.get("max_requests_per_run", 4)
            if self.requests >= limit:
                raise ProviderLimit(f"{self.name}: bu çalıştırmadaki istek limiti doldu ({limit}).")
            self.requests += 1
        body = {
            "model": self.model,
            "temperature": self.cfg["temperature"] if temperature is None else temperature,
            "max_tokens": self.cfg.get("max_tokens", 1200),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.cfg.get("reasoning_effort"):
            body["reasoning_effort"] = self.cfg["reasoning_effort"]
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
        msg = data["choices"][0]["message"]
        content = msg.get("content") or ""
        if not content.strip():
            # Düşünen modeller bazen bütün token'ları düşünmeye harcayıp cevabı boş bırakıyor;
            # o zaman düşünce metninde JSON var mı diye ona bak, yoksa boşluğu kayda geçir.
            content = msg.get("reasoning_content") or msg.get("reasoning") or ""
            log.write("empty_content", provider=self.name, model=self._model,
                      finish=data["choices"][0].get("finish_reason"), had_reasoning=bool(content))
        return content


# Eski ad: çekirdeğin geri kalanı ve testler NVIDIA istemcisini bu adla kullanıyor.
NvidiaClient = ChatClient


RETRY_WAIT_SECONDS = 15


class FallbackClient:
    """Önce rolün kendi sağlayıcısını dener; hata ya da limit olursa yedeğe (NVIDIA) geçer.

    Hata veren sağlayıcı bu çalıştırma boyunca bir daha denenmez.
    """

    def __init__(self, primary: ChatClient, fallback):
        self.primary = primary
        self.fallback = fallback
        self.dead = False
        self.used = primary

    @property
    def available(self) -> bool:
        return self.primary.available or getattr(self.fallback, "available", False)

    @property
    def model(self) -> str:
        return self.used.model

    @property
    def provider(self) -> str:
        return getattr(self.used, "name", "nvidia")

    def chat(self, system: str, user: str, temperature: float | None = None) -> str:
        if not self.dead:
            try:
                self.used = self.primary
                try:
                    return _call(self.primary, system, user, temperature)
                except urllib.error.HTTPError as e:
                    # 503 = sağlayıcı geçici olarak yoğun. Yedeğe geçmeden önce bir kez bekle.
                    if e.code != 503:
                        raise
                    print(f"[mycel] {self.primary.name} yoğun (503), {RETRY_WAIT_SECONDS} sn sonra tekrar")
                    time.sleep(RETRY_WAIT_SECONDS)
                    return _call(self.primary, system, user, temperature)
            except BudgetExceeded:
                raise
            except Exception as e:
                self.dead = True
                print(f"[mycel] {self.primary.name} başarısız, NVIDIA'ya geçiliyor: {e}")
                log.write("provider_failed", provider=self.primary.name, reason=str(e)[:200])
        self.used = self.fallback
        return _call(self.fallback, system, user, temperature)


def _call(client, system: str, user: str, temperature: float | None) -> str:
    """Sıcaklık verilmediyse istemcinin kendi varsayılanını kullan."""
    if temperature is None:
        return client.chat(system, user)
    return client.chat(system, user, temperature)


def role_client(cfg: dict, role: str, default, budget: Budget):
    """Rolün config'deki sağlayıcısı (council.role_providers) için istemci.

    Sağlayıcı tanımlı değilse ya da anahtarı yoksa varsayılan (NVIDIA) istemci döner,
    böylece anahtar eklenene kadar hiçbir şey değişmez.
    """
    name = cfg["council"].get("role_providers", {}).get(role)
    pcfg = cfg.get("providers", {}).get(name or "")
    if not pcfg:
        return default
    client = ChatClient(pcfg, budget, name=name)
    if not client.available:
        return default
    return FallbackClient(client, default)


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
