# Hızlı Metin ve Kod Karşılaştırıcı

## Ne yapar?

İki metin veya kod dosyasını satır bazlı karşılaştırır ve farkları vurgular. Tarayıcıda tamamen istemci taraflı çalışır, sunucuya veri gönderilmez.

## Nasıl çalışır?

1. İki metin alanına içerik yapıştırın veya dosya yükleyin (.txt, .md, .json, .js, .py, .html, .css, .xml, .csv, .log).
2. "Karşılaştır" düğmesine basın.
3. Farklar satır bazlı gösterilir; değişen satırlar içinde kelime bazlı vurgulama yapılır.
4. "Fark Özetini Kopyala" ile sonucu panoya alabilirsiniz.

## Sınırlılıklar

- Toplam girdi 5000 satırı geçerse karşılaştırma reddedilir ve Türkçe uyarı gösterilir.
- Çok büyük dosyalar için uygun değil: LCS tablosu bellekte tutulur (ortak baş/son satırlar kırpılır).
- Kopyalanan özet düz metindir (`-`/`+` önekli, yalnızca farklı satırlar).
- Karakter düzeyinde diff yok, sadece satır ve kelime bazlı.
- HTML enjeksiyonu yok; tüm metin `textContent` ile yazılır.
- Dış kütüphane kullanılmaz; diff algoritması el yazımıdır.

## Dosya yapısı

- `app/index.html` - Tek sayfalık arayüz
- `app/diff.js` - Satır bazlı LCS diff ve kelime bazlı vurgulama
- `app/app.js` - Uygulama mantığı (yapıştır, dosya yükle, karşılaştır, kopyala)
- `app/style.css` - Stil dosyası
- `tests/test_*.py` - Ağsız pytest testleri
