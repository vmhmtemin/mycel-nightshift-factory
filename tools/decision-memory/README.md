# Karar hafızası (decision-memory)

`state/backlog.json` içindeki `rejected` / `cancelled` işleri (slug, başlık, ret notu, tarih) indeksler;
yeni bir öneri eskiden reddedilmiş bir fikirle eşleşirse eski ret gerekçesini gösterir.

Kullanım: `python tools/decision-memory/decision_memory.py <slug> "<başlık>" "<spec>"`
(eşleşmede çıkış kodu 1, yoksa 0). API: `load_decisions`, `match_decision`, `normalize_text`, `decision_keywords`.

Eşleşme: aynı slug; başlık benzerliği ≥ 0.85; ret notu ile önerinin metni ya da eski spec ile yeni spec arasında
en az 3 ortak anahtar kelime ve küçük kümenin ≥ %50'si örtüşmesi.

Biçim notu: gerçek backlog'da ret gerekçesi `note` alanındadır (yoksa `reason`/`why`); tarih `source` alanındaki
`council:YYYYMMDD-...` değerinden türetilir. Plandan sapma: hook yok, araç yalnızca isteğe bağlı çalışır.
Salt okunur, ağsız, standart kütüphane.
