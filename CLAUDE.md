# Mycel — agent kuralları

Mycel kendi aletlerini yazarak büyüyen bir agent sistemi. Bu dosya her agent için bağlayıcıdır.

## Dokunulmaz alanlar (çekirdek)
`core/`, `config/`, `.github/`, `tests/core/`, `pytest.ini`, `DUET.md` ve bu dosya. Okuyabilirsin, değiştiremezsin.
Değiştirirsen guard döngüyü reddeder ve deneme başarısız sayılır.

## Nereye yazarsın
- Kendi görevinin klasörü: `tools/<slug>/`
- `docs/` sadece görev açıkça istiyorsa (Mycel Log paneli oraya yayınlanır)

## Hatlar
Her işin bir hattı var: `self` (Mycel'in kendi aracı), `gift` (Mehmet'e Mac arayüzü),
`money` (MVP, yayın yok). Göreve özel kurallar build prompt'unda gelir.

## Hook'lar
Bir araç her turdan sonra kendiliğinden çalışmalıysa `tools/<slug>/hook.json` ekler:
`{"after": ["council", "build"], "run": ["python", "tools/<slug>/x.py"]}`.
Sadece merge edilmiş araçlar çalışır; hook 2 dakikada bitmeli ve `python` ile çalışmalı.
- Ağ: varsayılan olarak yok. İstisna: config/mycel.json 'hook_network' listesinde izni olan
  araçların hook'u, hook.json'daki "network": ["alan.adı"] adreslerine anonim (anahtarsız)
  bağlanabilir. Testler her zaman ağsızdır: ağ çağrısını ayrı bir fonksiyona koy, testte
  sahte veriyle değiştir. Token/anahtar okuma, isteme ya da dosyaya yazma yok.
  Şu an izinli tek araç: `github-pulse-scout` → `api.github.com` (token yok, günde en fazla bir kez).

## Her araçta olması gerekenler
- `README.md`: ne yapar, nasıl çalışır (kısa)
- `tests/test_*.py`: pytest testleri, ağ kullanmadan
- Mümkünse sadece standart kütüphane

## Tarz
- Küçük, modüler, okunabilir Python. Fonksiyonlara kısa docstring.
- Kapsamı büyütme. Bitmiş küçük iş, yarım büyük işten iyidir.
- Sır (API anahtarı, token) asla dosyaya yazılmaz.

## Testlerde import
Testler `--import-mode=importlib` ile çalışır. Aracın modülünü testte şöyle içe aktar:
```python
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
```
