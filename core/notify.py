"""Mail bildirimi (Resend API).

Gerekli ortam değişkenleri:
  RESEND_API_KEY  - Resend anahtarı
  MAIL_TO         - bildirimlerin gideceği adres
  MAIL_FROM       - gönderen (doğrulanmış domain yoksa: onboarding@resend.dev)
Anahtar yoksa mail atılmaz, sadece konsola yazılır.
"""

from __future__ import annotations

import json
import os
import urllib.request


def send(subject: str, text: str) -> bool:
    key = os.environ.get("RESEND_API_KEY")
    to = os.environ.get("MAIL_TO")
    if not key or not to:
        print(f"[mycel] mail atlanıyor (anahtar yok): {subject}")
        return False
    body = json.dumps({
        "from": os.environ.get("MAIL_FROM", "Mycel <onboarding@resend.dev>"),
        "to": [to],
        "subject": f"[Mycel] {subject}",
        "text": text,
    }).encode()
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30):
            return True
    except Exception as e:  # Mail hatası döngüyü durdurmamalı.
        print(f"[mycel] mail gönderilemedi: {e}")
        return False
