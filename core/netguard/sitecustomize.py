"""Mycel ağ bekçisi: hook ve test süreçlerinde Python'un ağ erişimini sınırlar.

Çekirdek, agent kodunu çalıştırırken bu klasörü PYTHONPATH'in başına koyar ve
MYCEL_NET_ALLOW ortam değişkenini ayarlar (virgülle ayrılmış alan adları; boş = hiç ağ yok).
Python her açılışta sitecustomize'ı otomatik yüklediği için ayrıca bir şey yapmak gerekmez.

Bu bir savunma katmanıdır, kusursuz bir hapishane değildir: amaç, iyi niyetli ama hatalı
bir aracın izinsiz adrese gitmesini engellemek ve izin dışı denemeleri görünür kılmaktır.
"""

import os
import socket

_ALLOW_RAW = os.environ.get("MYCEL_NET_ALLOW")

if _ALLOW_RAW is not None:
    _ALLOWED = {h.strip().lower() for h in _ALLOW_RAW.split(",") if h.strip()}
    _LOCAL = {"localhost", "127.0.0.1", "::1"}
    _real_getaddrinfo = socket.getaddrinfo

    def _guarded_getaddrinfo(host, *args, **kwargs):
        name = (host.decode() if isinstance(host, bytes) else str(host or "")).lower()
        if name in _LOCAL or name in _ALLOWED:
            return _real_getaddrinfo(host, *args, **kwargs)
        raise OSError(f"Mycel ağ bekçisi: '{name}' adresine izin yok "
                      f"(izinli: {sorted(_ALLOWED) or 'hiçbiri'})")

    socket.getaddrinfo = _guarded_getaddrinfo
