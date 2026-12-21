# SQL Biçimlendirici ve Temizleyici

Sorguları sunucuya göndermeden tarayıcıda biçimlendiren küçük, tamamen istemci tarafı bir araç. Saf JS, harici bağımlılık ve CDN yok.

## Özellikler

- Anahtar kelimeleri BÜYÜK / küçük yapma ya da aynen bırakma (tanımlayıcılara dokunulmaz)
- Girinti ayarı: 2 veya 4 boşluk
- Tek satıra sıkıştırma (minify)
- Temel parantez ve tırnak denge denetimi
- Panodan yapıştırma ve tek tıkla kopyalama
- Tırnak içi metinler ve yorumlar (`--`, `/* */`) aynen korunur

## Kullanım

`app/index.html` dosyasını tarayıcıda açın, SQL'i yapıştırın, seçenekleri ayarlayıp "Biçimlendir"e basın.
Çekirdek fonksiyonlar (`formatSQL`, `minifySQL`, `checkBalance`) node'da `require("./app/app.js")` ile de kullanılabilir.

Testler: `python -m pytest tools/sql-formatlayici/tests -q` (ağ yok; node yoksa JS testleri atlanır).

## Sınırlılıklar

- Yalnızca yaygın ifadeler hedeflenir: SELECT/FROM/WHERE/JOIN/GROUP BY/ORDER BY/INSERT/UPDATE/DELETE.
- Tam SQL ayrıştırıcısı değildir; iç içe karmaşık sorgular (CASE blokları, çoklu CTE vb.) düzgün girintilenmeyebilir.
- Lehçe farkları (Oracle, PostgreSQL, MySQL, T-SQL...) dikkate alınmaz.
- Prosedürel SQL (PL/SQL, T-SQL blokları, saklı yordamlar) desteklenmez.
- Minify, `--` satır yorumundan sonra satır sonunu korur (aksi halde sorgu bozulur); bu yüzden çıktı yorum varsa birden fazla satır olabilir.
- Denge denetimi yalnızca parantez ve tırnakları kontrol eder, söz dizimini doğrulamaz.
