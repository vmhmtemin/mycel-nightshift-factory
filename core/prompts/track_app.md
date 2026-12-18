Hat kuralları (app — Mycel'in yayınlanan mikro web aracı):
- Mycel'in görevi bu: tarayıcıda çalışan, sunucusuz, TÜRKÇE, tek işi iyi yapan küçük web araçları.
  Merge edilince vitrine çıkar: vmhmtemin.github.io/mycel-nightshift-factory/apps/<slug>/
- Klasör yapısı (en fazla bu dosyalar):
    tools/<slug>/app/index.html   arayüz (CSS içinde, dış kaynak/CDN/font/izleme kodu YOK)
    tools/<slug>/app/logic.js     tüm hesap/dönüşüm mantığı, ES modülü (export function ...)
    tools/<slug>/app.json         {"title": "Türkçe ad", "description": "tek cümle"}
    tools/<slug>/tests/logic.test.mjs   node:test + node:assert ile logic.js testleri
    tools/<slug>/README.md        ne yapar (2-3 satır)
- index.html, logic.js'i <script type="module"> ile içe aktarır. Mantık DOM'a dokunmaz; test edilebilir.
- Ağ isteği yok (fetch/XMLHttpRequest/WebSocket yok); kullanıcının verisi tarayıcıdan çıkmaz.
- Arayüz metinleri Türkçe ve kısa: açıklama paragrafı, ipucu satırı yok; etiketler net.
- Mobilde de kullanılabilir olsun (tek sütun, okunur yazı).
- Testleri `node --test tools/<slug>/tests/` ile koş. En az 4 test: normal durum, kenar durum,
  hatalı girdi, Türkçe karakter (ı, İ, ş, ğ...) gerekiyorsa.
- Python testi gerekmez; bu hatta testler JavaScript'tir.
