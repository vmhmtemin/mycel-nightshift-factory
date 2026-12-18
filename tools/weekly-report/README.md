# Haftalık rapor

Son 7 günün olaylarını (`state/log.jsonl`) özetler: konsey turları, yapımlar, PR'lar ve kimin yazdığı, başarısızlıklar, yeni işler.
Her konseyden sonra hook olarak çalışır ve `state/weekly.md` dosyasını günceller. Elle: `python tools/weekly-report/weekly_report.py --stdout`
