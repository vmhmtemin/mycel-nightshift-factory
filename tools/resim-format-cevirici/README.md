# Hızlı Görsel Dönüştürücü ve Sıkıştırıcı

İstemci taraflı (Canvas API), sürükle-bırak destekli tek sayfalık Türkçe web aracı. WebP, PNG ve JPEG formatları arasında dönüşüm yapar; kalite ve boyut ayarları sunar. Dosyalar cihazda işlenir, sunucuya gönderilmez.

## Klasör yapısı
- `app/index.html` — Tek sayfalik arayüz
- `app/logic.js` — ES modülü: destek algılama, dönüştürme, boyut sınırlama
- `app/app.json` — Vitrin yayın bilgileri
- `tests/logic.test.mjs` — `node:test` testleri (gerçek `logic.js`, sahte canvas, ağsız)
- `tests/test_node_logic.py` — yukarıdakini pytest içinden çalıştırır

Çalıştırma: `python -m pytest tools/resim-format-cevirici/tests -q` (veya `node --test tools/resim-format-cevirici/tests/`).
Vitrin `app/` klasörünü `docs/apps/resim-format-cevirici/` altına kopyalar. Giriş görselleri en uzun kenarda 4096 px ile sınırlanır.

## Tarayıcı / format destek matrisi
| Özellik | Durum |
|---------|-------|
| WebP kodlama | Tarayıcıya bağlı (Safari'de sınırlı olabilir) |
| WebP çözme | Çoğu modern tarayıcıda desteklenir |
| PNG | Tüm tarayıcılar |
| JPEG | Tüm tarayıcılar |

WebP kodlaması desteklenmeyen tarayıcılarda çıktı otomatik olarak PNG'e düşer ve kullanıcıya görünür uyarı gösterilir.

## Gizlilik
Tüm işlemler Canvas üzerinde yerel olarak yapılır. Görsel dosyalar cihazınızın dışına çıkmaz.
