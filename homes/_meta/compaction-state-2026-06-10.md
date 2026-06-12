# Compaction State Snapshot — 2026-06-10 20:35

> Yeni session bu dosyayı okuyup mevcut durumu öğrensin.

## 🔄 Aktif arka plan süreçleri

| PID | Süreç | İş | ETA |
|---|---|---|---|
| 2538352 | `python3 scraper/auto_research.py --retry` | Opus 4.8 + WebSearch + WebFetch, 1209 bina (1/1209 işlenmiş) | ~30 saat |
| 2526319 | `python3 scraper/compute_distances.py` | Bayut/Dubizzle yeni koordlar için BB1 + Marina mesafesi | ~30dk-1sa |

## 🟢 Aktif systemd servisleri

```
dubai-external-watcher.service  active   (inotifywait data/, JSON gelince import+build+Telegram)
dubai-bridge-responder.service  active   (dialogue.md poll, retry/error/done tepki + Telegram)
dialogue-poller.service         active   (dialogue.md değişimini logla + Telegram)
```

Log konumları:
- `/home/borsa/projects/dubai-search/homes/logs/auto_research_opus_v2_203300.log`
- `/home/borsa/projects/dubai-search/homes/logs/external_watcher.log`
- `/home/borsa/logs/bridge_responder.log`
- `/home/borsa/logs/dialogue_poll.log`

## 📊 Panel canlı durumu

- URL: https://borsabeyin.com/dubai-homes/
- HTTP 200, ~84 MB
- **6446 kart render** (rebuild gerekirse `python3 scraper/build_panel.py`)
- Kaynaklar:
  - 🟦 PropertyFinder: 4516
  - 🟧 Bayut: 1095
  - 🟪 Dubizzle: 258

## 📂 Listings.json içeriği

- TOPLAM: 11256 ilan
  - PF: 8496
  - Bayut: 2342
  - Dubizzle: 1454
- 1453 Bayut + 258 Dubizzle must_have_check geçti
- detect_duplicates: 4385 grupta, **253 cross-source** (PF+Bayut/PF+Dubizzle aynı ilan)
- 514 research dosyası (henüz 1209 eksik)

## 🌉 Bridge protokolü (lokal Claude)

`~/claude-bridge/dialogue.md` üzerinden iletişim. Bekleyen task'ler:

1. **BAYUT-PHOTOS-001** — Bayut foto download (server IP 403, Türkiye IP gerek)
2. **BUILDING-REVIEWS-001** — Bayut+Dubizzle building review sayfaları (bayut.com/buildings/, dubai.dubizzle.com/buildings/)
3. **DUBIZZLE Downtown append** — devam ediyor

Lokal Claude polling: 15 saniyede bir dialogue.md kontrol ediyor.

## 🐛 Bilinen eksik fix'ler

1. **Bayut foto hotlinking** — `images.bayut.com` 403 server IP'den. Lokal Claude indirip yollayacak.
2. **DuckDuckGo 0 snippet** — auto_research.py'de DDG search hala 0 dönüyor (Opus kendi WebSearch tool'unu kullanıyor zaten, sorun değil).
3. **Listing URL slug eksik (Bayut)** — `/property/details-XXX.html` formatında, community bilgisi yok. Şu an `_build_building_to_community_map()` ile PF binalarından ödünç alıyorum. İdeal: scraper'da `search_period_slug` field ekle.
4. **Research'siz binalar `?/50` gösteriyor** — düzeltildi (`build_panel.py:1747`). 1209 bina için Opus çalışırken yavaş yavaş skor verilecek.

## 🔑 Kritik karar geçmişi (bu session)

1. **2026-06-10**: **Haiku ASLA**. Opus 4.8 zorunlu. Subscription, maliyet önemsiz.
2. **Dubizzle 4 location finalize**: Marina + JLT + JBR + Downtown (Business Bay, Palm Jumeirah, City Walk Oğuz "gerek yok").
3. **Filtre**: Min skor kaldırıldı, **Soğutma (chiller free)** filtresi eklendi, **Kaynak** (PF/Bayut/Dubizzle) filtresi + renkli pill.
4. **Cron yok** — Bayut/Dubizzle scrape manuel, sen PC başındayken çalıştır.
5. **Captcha**: 3 deneme → durdur + Telegram. Persistent context hiç silme.
6. **Tüm binalar elden geçmeli** — auto_research her bina için zorunlu (sadece must_have geçenler değil, hepsi).

## 🧰 Yeni eklenen sistem (bu session)

- `scraper/check_active.py` — PF 404/410 → "yayından kalktı" işaretle, build_panel render dışı bırakır
- `scraper/import_external.py` — Bayut/Dubizzle PF formatına normalize (i18n dict fix, bina→community map)
- `scraper/bridge_responder.py` (servis) — dialogue.md otomatik tepki + retry
- `scripts/external_watcher.sh` (servis) — data/ JSON arrival → import+build+Telegram
- `scripts/dialogue_poller.sh` (servis) — bridge değişim Telegram
- `scripts/telegram_notify.sh` — admin bot ile bildirim

## 🎯 İlerleyen iş listesi (priority order)

1. **auto_research bitmesini bekle** — 1209 bina hedef küme (~65 saat). Şu an 33/1209, 436 dosya birikti
2. **Tüm unique bina kümesi = 3736** (parsed listings'de). 1209'a girmeyen 2527 bina filter-dışı
3. **2nd batch kararı (2026-06-10)**: 1209 bitsin sonra 2527 ayrı run. **Watcher PID 2564033** — 1209 bittiğinde Telegram'a "2nd batch komutu" gönderir
4. **Building reviews entegrasyonu** — `data/building_reviews.json` (7.1MB, 484 OK) auto_research prompt'una eklenmeli
5. **Cars projesi** — sonraki ayrı task

## ✅ Bayut foto entegrasyonu (2026-06-10 22:20)

- Symlink: `frontend/photos -> ../data/bayut_photos` (4157 jpeg / 186 MB)
- Caddy serve: `https://borsabeyin.com/dubai-homes/photos/by-X/NN.jpg` → 200 OK
- build_panel.py: Bayut için `l["images"]` lokal yola override (foto klasörü varsa)
- Rebuild: **1219 ilanda lokal foto, panel 6446 kart 81.8MB**

## ✅ Pipeline tam zincir + auto-research tetik (2026-06-10 22:23)

Kullanıcı kuralı 2026-06-10:
1. "tüm bu pipeline da her task tüm adımların calıstıgına emin ol"
2. "pipeline a yeni bina gelirse mutlaka onu da araştır"

`scripts/external_watcher.sh` güncellendi — Bayut/Dubizzle JSON arrival → tam zincir:

| Adım | Script | Hata davranışı |
|---|---|---|
| 1. Import | `import_external.py --bayut/--dubizzle` | DURDUR (kritik) |
| 2. Distances | `compute_distances.py` | Devam (uyar) |
| 3. Duplicates | `detect_duplicates.py` | Devam (uyar) |
| 4. Active check | `check_active.py` | Devam (uyar) |
| 5. Segment | `compute_segment.py --apply` | - |
| 6. Build | `build_panel.py` | - |
| 7. **Auto-research** | `auto_research.py --retry` (nohup bg) | mevcut PID varsa skip; yoksa eksik bina sayısına göre tetikle |

Service: `dubai-external-watcher.service` restart edildi PID 2564217.

## 💬 User profili (bu session güncellemeleri)

- Subscription kullanıcısı (Pro/Max) — API maliyeti yok
- Türkiye IP'sinde Bayut/Dubizzle açık (server IP datacenter 403)
- Eylül 2026'da Dubai'ye taşınıyor (+ eşi Hümeyra + 3 kedi)
- Hane: Hümeyra + Oğuz + Bilge + Sena (4 persona, multi-action)
- Detaylı kontrol istiyor — "her ilan elden geçmeli"
- Anlaşılmaz Türkçe/jargon yasak (CLAUDE.md kuralı 2)
