# Karusel Kod Üretici

Kütüphanesiz, CDN'siz bir karuseli tek bir HTML/CSS/JS bloğu olarak üreten, tarayıcıda çalışan araç.

## Kullanım

1. `app/index.html` dosyasını tarayıcıda açın.
2. Slayt ekleyin (en fazla 10): görsel URL'si ya da düz renk, isteğe bağlı başlık.
3. Otomatik oynatma, yön okları ve noktaları ayarlayın.
4. **Kopyala** ile kodu alıp sayfanızın `<body>` bölümüne yapıştırın.

## Davranış

- Önizleme, üretilen kodun kendisini `sandbox="allow-scripts"` iframe'inde gösterir.
- Başlık ve URL kaçışlanır. URL olarak yalnızca `http`/`https` ve göreli yol kabul edilir; uymayan slayt koda eklenmez ve ekranda bildirilir. Boşluk `%20` olarak yazılmalıdır.
- Göreli görsel yolları, kodu yapıştırdığınız sayfaya göre çözülür; önizlemede görünmeyebilir.
- Tek slaytta ok, nokta ve otomatik oynatma eklenmez.

## Dosyalar ve test

- `app/generator.js`: DOM'dan bağımsız `buildCarousel(slides, options)` fonksiyonu
- `app/script.js`, `app/index.html`, `app/style.css`: arayüz

`python -m pytest tools/karusel-yapici/tests -q`

Testler, arayüzün kullandığı JS kodunun kendisini çalıştırmak için Node.js ister (ayrı bir Python kopyası tutulmaz); Node yoksa bu testler atlanır.
