# GitHub Pulse Scout

`keywords.json`'daki en fazla 5 kelime için GitHub arama API'sini (anonim, token yok) çağırır:
son 7 günde **oluşturulmuş** (`created:>`) repoları yıldıza göre, kelime başına en fazla 10 sonuçla listeler.
Ad, yıldız, dil, lisans, açıklama ve `state/backlog.json` ile eşleşme `docs/pulse.html` sayfasına yazılır
(HTML kaçışlı, dış kaynak yok). Yalnızca metadata raporlanır, dış kod kopyalanmaz.

- Anonim arama dakikada 10 istekle sınırlı; bu 5 kelimeye yeter. İstekler arası 6 sn beklenir, toplam 100 sn aşılırsa kalan kelimeler atlanır ve raporda yazılır.
- 403/429'da durulur, hata rapora yazılır.
- Günde bir kez: `docs/pulse-state.json` bugünün (UTC) tarihini taşıyorsa ağa çıkılmaz. Hiçbir kelime taranamadıysa rapor yazılmaz ve tarih kaydedilmez.
- `hook.json`: her konsey turundan sonra çalışır (ağ izni `config/mycel.json` `hook_network` içinde).

```
python tools/github-pulse-scout/scout.py [--out rapor.md]
python -m pytest tools/github-pulse-scout/tests -q
```

Plandan sapma: `search_repos` ve `run_scout` birkaç isteğe bağlı parametre (backlog yolu, sleep, clock) daha alır; testler bekleme yapmasın diye.
