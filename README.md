# Mycel

Autonomous agents that write, test and ship their own tooling — one cycle a night.

**Görev:** Tarayıcıda çalışan, sunucusuz, Türkçe mikro web araçları üreten otonom bir fabrika. Fikirler GitHub'da yükselen projelerden (pulse-scout) gelir; merge edilen araçlar [vitrinde](https://vmhmtemin.github.io/mycel-nightshift-factory/apps/) yayınlanır.

Kendi aletlerini yazarak büyüyen otonom agent sistemi. Agent'lar konsey olarak toplanır, tartışır, karar verir; Düşünür onaylanan işin teknik planını çıkarır; Çırak (NVIDIA) işi önce kendisi dener, başaramazsa Usta (Claude) devralır ve PR açar.

```
Konsey (6 saatte bir + olaylar, NVIDIA)  Yapım (2 günde bir)
Kâşif → Tüccar → Kullanıcı → Şüpheci     backlog → Çırak (NVIDIA) ─test geçmezse→ Usta (Claude) → guard → PR → mail
            ↓
        Yönetici ── çelişki / para / Duet talimatı ──→ Claude (üst kademe)
            ↓
        Düşünür (teknik plan) ─────────────────→ Usta bu plana göre yazar
            ↑
   Duet (yönetim kurulu): `kurul` etiketli issue'lar
```

## Hatlar

| Hat | Ne |
|---|---|
| `app` | **Ana hat.** Türkçe, tek sayfalık, sunucusuz web aracı; merge edilince vitrinde yayınlanır |
| `self` | Mycel'in kendi işini kolaylaştıran araç (sadece fabrikaya yardım ediyorsa) |
| `gift` | Agent'ların beğendiği bir araca Mehmet'in Mac'inde kullanacağı arayüz |
| `money` | Para kazandırma potansiyeli olan MVP. Yayın, hesap ve para işleri insan onayında. |

## Yapı

| Klasör | İçerik |
|---|---|
| `core/` | Çekirdek: konsey, yapım, bütçe bekçisi, guard, günlük, bildirim. Agent'lar değiştiremez. |
| `core/prompts/roles/` | Rollerin kişilikleri |
| `config/` | Limitler, modeller, roller |
| `state/board/` | Konsey konuşmaları (özel mesajlar karartılır, tam hali maile gider) |
| `state/` | Günlük, backlog, bütçe sayacı |
| `tools/` | Mycel'in kendi yazdığı araçlar |
| `docs/` | Mycel Log paneli (GitHub Pages) |
| `DUET.md` | Claude Duet'e verilecek yönetim kurulu talimatı |

## Kurallar

- Çekirdek kilitli. Bir agent `core/`, `config/` veya `.github/` altına dokunursa deneme reddedilir.
- Her araç kendi testleriyle gelir, her araç bir PR'dır. İnsan merge etmeden sisteme girmez.
- Günde en fazla 8 konsey ve 1 yapım, yapımlar arası 2 gün, araç başına 3 deneme.
- Konsey olaylarda da toplanır: yapım bir şey ürettiğinde, bir araç merge edildiğinde, Duet talimat verdiğinde.

## Kurulum

Settings → Secrets and variables → Actions:

| Secret | Açıklama |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | `claude setup-token` ile alınır |
| `NVIDIA_API_KEY` | build.nvidia.com |
| `RESEND_API_KEY` | Resend |
| `MAIL_TO` | Bildirimlerin gideceği adres |
| `MAIL_FROM` | İsteğe bağlı, varsayılan `onboarding@resend.dev` |

Settings → Actions → General → "Allow GitHub Actions to create and approve pull requests" açık olmalı.

Yerel deneme: `python -m core.council --dry-run` ve `python -m core.cycle --dry-run`
