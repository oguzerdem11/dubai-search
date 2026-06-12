# Dubai Home Search — Proje memory (auto-load)

> Compaction sonrası yeni Claude bu dosyayı öncelikle okumalı. Detay için `_meta/listing-evaluation-workflow.md`.

## 🔴 0. MODEL = OPUS 4.8 (2026-06-10 — sertleştirildi)

**ASLA HAİKU KULLANMA.** Subscription kullanıcısı, API maliyeti önemsiz, kalite kritik.
- `auto_research.py`: `CLAUDE_MODEL = "claude-opus-4-8"` + `--allowedTools "WebSearch,WebFetch"`
- Tüm subprocess `claude --print` çağrılarında `--model claude-opus-4-8` zorunlu
- Yeni script yazarken default model = Opus 4.8
- Haiku/Sonnet kullanmadan önce kullanıcıdan açık onay al

User trigger: "subscription kullanıyorum ben API önemli değil böyle bir hatayı nasıl yaparsın" (2026-06-10).

## 🔴 1. EN KRİTİK KURAL — kanıt olmadan TEK BİR VERİ koyma

Her sayı/iddia için: ya kaynak URL ya direkt alıntı. Yoksa `null` / "Veri yok" / atla. **Uydurma yasak.**

User trigger'ları: "asla ama asla kanıt olmadan veri koyma", "uydurma bilgi yazmıyorsun" (teyit).

## 🔴 2. JARGON YASAK — temiz Türkçe (eşi İngilizce bilmiyor)

User trigger (2026-05-28): "PF nin ne oldugunu okuyan nasıl anlasın", "anlaşılmaz seylero lmayacak demedim mi", "Gezi sırasında: 91 kat — bu ne demek?", "HOA'ya teyit ettir : bu ne demek"

Tüm metinleri (recommendation, flag body, evidence quote) bu sözlüğe göre yaz:

| YANLIŞ | DOĞRU |
|---|---|
| PF | PropertyFinder yorum sitesi (veya "Site puanı" gibi bağlam) |
| HOA | bina yönetimi |
| Bayut | emlak sitesi |
| concierge | resepsiyon |
| CCTV | kapalı devre kamera |
| BB1 | Mazaya BB1 (iş yerine) |
| amenity | olanak |
| kırılım | puan ayrıntısı / puanlar |
| chiller free | soğutma ücretsiz |
| SZR | Sheikh Zayed Yolu |
| breakdown | puan ayrıntısı |
| pet-friendly | kedi/köpek izinli |
| recladding | dış kaplama yenileme |
| amenities/facilities | olanaklar |

Sadece ikon yetmez — link butonlarına text + arkaplan + border ekle (kullanıcının görmesi için).

## 🔴 3. KALİTE ELEYİCİ (sertleştirildi 2026-05-28)

User kuralı: "Koku/böcek ≤ 3 yap tüm ilanlar için. koku ve böcek için kalite 5 olmalı. belki 4 e inebiliriz ama 4 altı asla kabul edilemez"

Eşikler (build_panel.py score_listing içinde, her fail için -5 penalty + ELENDİ tag + sıralamada dipte):
- **smell_pest ≤ 3** → ELENDİ (3 kedi için sıfır tolerans, ideal 5, alt sınır 4)
- **pets ≤ 2** → ELENDİ (bina kuralı pet sorunlu)
- **parking == 0** → ELENDİ (otopark yok)
- **courier == 0** → ELENDİ (resepsiyon/lobi yok)

## 🔴 4. RECOMMENDATION FORMATI (zorunlu)

Her bina için `recommendation` alanı bu yapıda olmalı (overall_assessment KULLANILMIYOR artık — birleştirildi):

```
🏆/🏷️/🚨 [GÜÇLÜ ADAY / ORTA / ELENDİ / ZAYIF] — [tek cümle özet]

[1-2 cümle ana değerlendirme]

📋 Sakinler ne diyor (PropertyFinder sitesinde X değerlendirme, ortalama Y/5):
• İsim: 'Türkçe alıntı.'
• İsim: '⚠️ Negatif Türkçe alıntı.'

⚠️ NEDEN ELENDİ / DİKKAT: ...

🏢 Olanaklar (emlak sitesinde teyitli): kedi/köpek izinli, kapalı otopark, havuz, resepsiyon, vs. Geliştirici: X (yıl), kat, daire sayısı.

💰 Mali: X ilan var, yıllık Y-Z bin AED. Chiller (soğutma) ...

🚗 İş yerine (Mazaya BB1, JLT): araba A dakika (B km), yürüme C dakika (D km).

🔍 Gezide ne yap: somut kontrol listesi (drenajı kokla, kaçıncı kat sor, vs).
```

## 🔴 5. AMENITY PARSE (parse.py — 2026-05-28 fix)

PF kodları DOĞRULANMIŞ (153 ilan scan):
- **SY** = Shared Gym (önceden "GY" yoktu PF'de — BUG)
- **AC** = Central A/C (önceden "CA" yanlıştı)
- **CS** = Concierge (önceden "CO" yanlıştı — **CO aslında Children's Pool**)
- **BK** = Kitchen Appliances (önceden "KA" yanlıştı)
- **BR** = BBQ, **LB** = Lobby, **WC** = Walk-in Closet, **VW** = View of Water, **BL** = View of Landmark, **PR** = Children's Play Area, **PG** = Private Garden, **PJ** = Private Jacuzzi, **PY** = Private Gym, **SS** = Shared Spa, **MS** = Maid Service

**Description fallback ZORUNLU** — PF her zaman amenity flag işaretlemez. Description'da "Chiller Free", "Fully equipped gymnasium", "24-Hour Security and Concierge" gibi keyword'ler de TRUE yapılır (parse.py AMENITY_KEYWORDS dict).

User trigger: "ya sadece pf kodlarına bakamazsın. acıklamalarda geçiyor mu dıye bakman lazım"

## Proje özet

- **Kullanıcı**: BI Manager, Eylül 2026 Türkiye → Dubai taşınması
- **Hane**: + eşi + 3 kedi
- **Bütçe**: ≤ 90.000 AED/yıl
- **İş yeri**: Mazaya Business Avenue BB1, **JLT** (Wikipedia: 25.0689°N, 55.1456°E). Business Bay DEĞİL.
- **Hedef bölge**: Dubai Marina, JBR, Bluewaters Island (canlı bölge tercihi)
- **Eleyici (sayısal)**: ≥70 m², ≥2 banyo, pet allowance flag, ≤90k AED, 1-2BR

## Pipeline

1. `scraper/scrape_all.py` → PF search'ten ilanları topla
2. `scraper/parse.py` → `__NEXT_DATA__` JSON parse + description keyword fallback → `data/parsed/listings.json`
3. `scraper/compute_distances.py` → unique koordinatlar için OSRM driving + OSM foot → `data/distances/<lat>_<lng>.json`
4. **Bina-seviyesi research** (her unique bina için, sequential — bitmeden bir sonrakine geçme):
   - WebFetch: PF building-reviews / area-insights + Bayut + (varsa) developer
   - WebSearch: bina ismi + Dubai Marina + review/smell/pest/demographics
   - 6 kriter puanla (Otopark/Pet/Koku-böcek/Kurye/Canlılık/Demografi) — kanıt yoksa null
   - **recommendation alanı** — yukarıdaki format, temiz Türkçe
   - Kaydet: `data/research/<community-slug>__<building-slug>.json`
5. `scraper/build_panel.py` → HTML render, Caddy yayın (`/dubai/`)

## Çalışan kaynaklar (test edilmiş)

✅ PF building-reviews: `https://www.propertyfinder.ae/en/building-reviews/dubai/<comm>-<bina>.html`
✅ PF area-insights (daha detaylı): `https://www.propertyfinder.ae/en/area-insights/dubai/<community>-<bina>` (user uyarısı 2026-05-28: bu URL detaylı yorumlar getirir, "PF area-insights bak detaylı yorumlar var" demişti)
✅ Bayut buildings: `https://www.bayut.com/buildings/<bina-slug>/` (bazen JS-render yüklenmiyor)
✅ Select Group developer pages
✅ WebSearch tool (Google snippets — US region)
✅ OSRM driving (`router.project-osrm.org`)
✅ OSM foot routing (`routing.openstreetmap.de/routed-foot`)

## Çalışmayan kaynaklar (uydurma uyarısı)

❌ Reddit search (bot-wall, OAuth gerek)
❌ ExpatForum (HTTP 409 anti-bot)
❌ Brave Search direct curl (HTTP 429 IP rate-limit)
❌ Google direct curl (JS-render, snippet boş)
❌ FlatReviews search endpoint (404)
❌ OSRM walking public (driving fallback)
❌ Haversine × sabit km/h "drive süresi" (UYDURMA — gerçek route gerek)

## Yayın

- Domain: `borsabeyin.com/dubai/` (Caddy → `/etc/caddy/Caddyfile` `handle /dubai/*`)
- Public, no auth
- Static HTML — `python3 scraper/build_panel.py` ile yenile

## UI özellikleri (build_panel.py)

- **Info panel** default AÇIK (`<div class="info-panel open">`)
- **Filtre satırı**: Bölge (Marina/JBR/Bluewaters/Tümü) + Eşya (Eşyalı/Boş/Yarı/Belirtilmemiş/Hepsi) + Sıralama (Skor↓↑/Fiyat↑↓/m²↓↑/BB1 mesafe/İsim) — her sort option için JS handler MUTLAKA
- **Default sıralama**: Skor (yüksek → düşük)
- **Recommendation kutusu**: kart üstünde, collapse DIŞINDA — kullanıcı detayı açmadan görür (sarı arkaplan, lamba ikonu)
- **Quality eleme banner**: kırmızı arkaplan, "ELENDİ — Kalite kriteri: [chip'ler]" formatında, kart en tepesinde
- **Amenity chip'leri**: 5 ana + extra chip'ler (Resepsiyon, 7/24 Güvenlik, Merkezi A/C, Balkon, Beyaz eşya, Gömme dolap, Hizmetli odası, Özel bahçe, Özel jakuzi, Spa, Çocuk havuzu, Çocuk oyun, BBQ, Lobi, Su manzarası, vs)
- **Skor /35**: 6 kriter × 5 = 30 max + amenity bonus (Chiller +3, Pool +1, Gym +1) = 5 max. Her kalite-eleyici fail için -5 penalty.
- **Mesafe**: gerçek yol mesafesi (OSRM/OSM cache'ten) — kuş uçuşu FALLBACK YOK
- **Rejected + quality-rejected hep dipte** (hangi sort seçilirse seçilsin)
- **İlanı aç linki**: başlığın yanında mavi pill ("↗ İlanı aç") — sadece ikon yetmez

## Mevcut durum (2026-05-28)

- **41 unique bina**, hepsi Dubai Marina (JBR/Bluewaters search yapılmadı — scrape_all.py'de `l=50` sadece Marina)
- **153 ilan** sayısal kriteri geçen
- **23/41 bina** research tamamlanmış (14'ü temiz Türkçe recommendation ile güncellenmiş)
- **18 bina** araştırılmamış: Yacht Bay, Sparkle Tower 3, Marina Sail, Cascades Tower, Marina Wharf 2, Time Place Tower, 5242 Tower 2, Marina View, Marina Quays, The Belvedere, Marina Pearl, Marina Diamond 2, Marina Diamond 5, Aurora Tower, Trident Bayside, Marina Living, Marina Terrace, "Dubai Marina" (PF yanlış isim kayıt)
- **4 mevcut bina** recommendation eksik veya eski format: The Zen Tower, Marina View Tower B (kakroach!), Marina Quays West, The Torch

### Mevcut binaların durumu (recommendation temizliği yapıldı/yapılmadı):

**✅ Temiz recommendation (14 bina):**
- The Point (ELENDİ — koku+karınca)
- Dream Tower 1 (ELENDİ — koku+sızıntı+gürültü)
- Escan Tower (GÖR — yeni yönetim iyileşmiş)
- Manchester Tower (ELENDİ — 1 koku şikayeti, yeni eşik)
- Elite Residence (GÜÇLÜ ADAY — Marina'nın iyilerinden)
- Princess Tower (ELENDİ — küf + paylaşımlı daire)
- Marina Crown (ELENDİ — otopark kokusu)
- The Royal Oceanic (ZAYIF — asansör bozuk)
- Sulafa Tower (GÖR — yenilenmiş + yangın geçmişi)
- DEC Tower 1 (GÜÇLÜ ADAY — bakım iyi, iş yerine yakın)
- The Waves Tower A (🏆 EN GÜÇLÜ — 4.6/5)
- DEC Tower 2 (İYİ — DEC1 kardeşi)
- Ocean Heights (ELENDİ — pet politikası çelişkili)
- Dorra Bay (ELENDİ — otopark garaj çöküşü)
- Botanica Tower (İYİ ADAY)
- Opal Tower Marina (BİLGİ YETERSİZ)
- Zumurud Tower (ELENDİ — bina girişi çöp kokusu)
- Marina View Tower A (ORTA — pencere yapı kusuru)
- MAG 218 (GÜÇLÜ ADAY — bakım Marina'nın en yükseği)

(Aslında 19 bina yapıldı, 14 ilk kabaca + 5 sonradan temizlendi)

**⏳ Yarım kalan/eski format (4 bina):**
- The Zen Tower
- Marina View Tower B (KAKROACH — kesin ELENDİ ama recommendation eski format)
- Marina Quays West
- The Torch (YANGIN GEÇMİŞİ — recommendation eski format)

**🆕 Araştırılmamış (18 bina)**: bkz. yukarıdaki liste.

## JSON şeması (data/research/*.json)

```json
{
  "building_name": "...",
  "community": "Dubai Marina",
  "fetched_at": "ISO date",
  "sources": { "pf_building_reviews": "...", "bayut_buildings": "..." },
  "pf_overall_rating": {"score": 4.0, "count": 27},
  "pf_breakdown": {"maintenance": 4.4, ...},
  "developer_year": "...",
  "recommendation": "🏆 ... formatına göre",
  "overall_assessment": "...",  // ARTIK RENDER'DA YOK ama JSON'da hala duruyor (cleanup pending)
  "scores": {
    "parking": {"val": 4, "conf": "high", "evidence": [...]},
    "pets": {...},
    "smell_pest": {...},
    "courier": {...},
    "liveliness": {...},
    "demographics": {...}
  },
  "flags": [
    {"kind": "red"|"green", "title": "...", "body": "...", "source_url": "..."}
  ],
  "real_distance_to_bb1": {
    "driving_km": 4.12, "driving_min": 7.5, "driving_source": "OSRM ...",
    "walking_km": 1.72, "walking_min": 23, "walking_source": "OSM ..."
  }
}
```

## Sıradaki adımlar (post-compact 2026-05-28 08:30)

1. **📷 Fotoğraf galerisi TÜM ilanlara açılacak** — `scraper/build_panel.py`'de `if l.get("listing_id") == "82811534"` POC check'ini kaldır → tüm ilanlar `📷 Fotoğraflar (N)` butonu görsün. JS + CSS hazır, sadece check kaldırılacak.
2. Beğenirse `photo_duplicate.py` çalıştırılabilir → aynı fotoğraf paylaşan ilanlara "🔄 X ilanı ile AYNI" banner eklensin.
3. **Toplam durum**: 173 ilan (164 PF + 9 Dubizzle), 48 bina research. 5 buton karta (Hümeyra/Oğuz/Kararsız/Shortlist/Notlar). API: actions + notes + delete. Mobile responsive. Harita pin sync (görünür filtreyle senkron). Segment badge "tıkla" hint. Info panel default KAPALI + "Nasıl çalışır?" pill. Karta semantik renkler.

## User feedback notları (bu konuşmadan)

- Sürekli küfür gelse de kuralları kabul edip ilerle. Sinir = haklı + acele.
- Soru sorma — auto-mode active, devam et. Ama net plan sun.
- "Tek tek bitir" — bina başına tüm research bitsin
- Her batch'te render + publish göster (3-4 binada bir)
- Anlaşılmaz şeyler YAZMA — eşi İngilizce bilmiyor
- Sadece ikon yetmez butona, text + arkaplan + border ekle

Detaylı workflow: `_meta/listing-evaluation-workflow.md`
