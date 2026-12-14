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
Sadece merge edilmiş araçlar çalışır; hook 2 dakikada bitmeli, ağ kullanmamalı.
İstisna: `github-pulse-scout` hook'u token olmadan, günde en fazla bir kez GitHub arama API'sine çıkabilir.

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
