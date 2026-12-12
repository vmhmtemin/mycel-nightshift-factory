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
import urllib.error
import urllib.request


def send(subject: str, text: str) -> bool:
    key = os.environ.get("RESEND_API_KEY")
    to = os.environ.get("MAIL_TO")
    missing = [n for n, v in (("RESEND_API_KEY", key), ("MAIL_TO", to)) if not v]
    if missing:
        print(f"[mycel] mail atlanıyor ({', '.join(missing)} yok): {subject}")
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
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            # Resend'in önündeki koruma varsayılan Python-urllib kimliğini reddediyor.
            "User-Agent": "mycel/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30):
            print(f"[mycel] mail gönderildi: {subject}")
            return True
    except urllib.error.HTTPError as e:  # Mail hatası döngüyü durdurmamalı.
        detail = e.read().decode(errors="replace")[:300]
        print(f"[mycel] mail gönderilemedi: HTTP {e.code} {detail}")
    except Exception as e:
        print(f"[mycel] mail gönderilemedi: {e}")
    return False


if __name__ == "__main__":
    # Deneme maili: python -m core.notify
    import sys
    sys.exit(0 if send("Deneme", "Mycel mail ayarları çalışıyor.") else 1)
