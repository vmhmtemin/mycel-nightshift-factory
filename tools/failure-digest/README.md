# Hata özeti

`state/log.jsonl` dosyasını salt okunur okuyup markdown rapor basar (ağ yok, dosya yazmaz, sadece stdlib).

    python tools/failure-digest/failure_digest.py [log_yolu]

Raporlar: build_failed (araç/iş + neden, sayı, son tarih), hook_failed (araç, aşama, neden), apprentice_handoff (iş başına sayı), pr_opened ile iş sahipliği (Çırak/Usta/bilinmiyor) ve sonda `Bozuk satır: N`.

## Log alanları
Gerçek log şu an `time`, `event`, `item`, `reason` kullanıyor. Araç/iş `tool`, `item` veya `job` alanından, tarih `timestamp` veya `time` alanından okunur. `stage` (council/build) ve `built_by` (apprentice/master) opsiyoneldir; eksikse `bilinmiyor` yazılır, tahmin yürütülmez. Şu an log'da `built_by` yazılmadığı için sahiplik çoğunlukla `bilinmiyor` çıkar.

Sapma: Düşünür'ün planındaki alan adlarına ek olarak gerçek şemadaki `item`/`time` da kabul edilir.
