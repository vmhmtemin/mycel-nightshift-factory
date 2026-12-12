# Mycel

Autonomous agents that write, test and ship their own tooling — one cycle a night.

Kendi aletlerini yazarak büyüyen otonom agent sistemi.

Her gece bir döngü çalışır: sistem günlüğüne bakar, nereye takıldığını bulur, bunu çözecek küçük bir araç yazar, test eder ve PR olarak açar. PR merge edilince araç Mycel'in parçası olur.

```
reflect (NVIDIA) → seç → build (Claude Code) → test → guard → PR → mail
```

## Yapı

| Klasör | İçerik |
|---|---|
| `core/` | Çekirdek: döngü, bütçe bekçisi, guard, günlük, bildirim. Agent'lar değiştiremez. |
| `config/` | Limitler ve ayarlar. |
| `state/` | Günlük (`log.jsonl`), backlog, bütçe sayacı. |
| `tools/` | Mycel'in kendi yazdığı araçlar. |
| `docs/` | Mycel Log paneli (GitHub Pages). |

## Kurallar

- Çekirdek kilitli. Bir agent `core/`, `config/` veya `.github/` altına dokunursa deneme reddedilir.
- Her araç kendi testleriyle gelir. Test geçmezse PR açılmaz.
- Her araç bir PR'dır. Bir insan merge etmeden sisteme girmez.
- Günde en fazla bir döngü, araç başına en fazla üç deneme.

## Kurulum

Repo → Settings → Secrets and variables → Actions:

| Secret | Açıklama |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` ile alınır |
| `NVIDIA_API_KEY` | build.nvidia.com |
| `RESEND_API_KEY` | Resend |
| `MAIL_TO` | Bildirimlerin gideceği adres |
| `MAIL_FROM` | İsteğe bağlı, varsayılan `onboarding@resend.dev` |

Repo → Settings → Actions → General → "Allow GitHub Actions to create and approve pull requests" açık olmalı.

Yerel deneme: `python -m core.cycle --dry-run`
