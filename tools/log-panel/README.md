# Mycel Log paneli

`state/log.jsonl`, `state/backlog.json` ve `state/board/*.json` dosyalarını okuyup
tek dosyalık, koyu temalı, dış kaynaksız `docs/index.html` üretir.

Bölümler: konsey sohbet akışı (rol başına renk, tur sonunda vurgulu Yönetici kararı),
backlog durumu, son yapımlar (`pr_opened`), başarısız denemeler (`build_failed`, `pr_failed`).

## Çalıştırma

```
python tools/log-panel/build.py
```

Sadece standart kütüphane kullanır. Testler: `python -m pytest tools/log-panel/tests -q`
