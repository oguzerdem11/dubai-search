# Dubai ev arama — bir ilanı değerlendirme adımları

> Bu dosya **kanıta dayalı** ilan değerlendirme akışını madde madde anlatır. Compaction sonrası yeni Claude bu dosyayı okur, aynı disiplinle devam eder.
>
> **EN ÖNEMLİ KURAL:** Kanıt olmadan tek bir veri bile koyma. Her sayı/iddia için ya kaynak URL ya alıntı olmalı. Uydurma yasak (Kural #1 + feedback_verify_before_promise).

---

## 0. Genel akış

```
PF JSON (cache) → Eleme (must-have) → Bina-seviyesi research → Skor + Flag → OSRM mesafe → Render → Yayın
```

İlan kimlik kaynağı: `~/projects/dubai-search/homes/data/raw/listing_<id>.html` (PF __NEXT_DATA__ JSON dahili).
Parse çıktısı: `data/parsed/<id>.json` + `data/parsed/listings.json` (combined).
Research çıktısı: `data/research/<community-slug>__<building-slug>.json`.
Render çıktısı: `frontend/index.html` (Caddy → `https://borsabeyin.com/dubai/`).

---

## 1. PF JSON'dan çekilen kanıtlı veri (mevcut cache)

Hiçbir external request gerek YOK, sadece HTML'i parse et:
- `listing_id`, `listing_url`, `scraped_at`
- `building_name`, `community`, `sub_area`, `address_full`
- `coordinates` (lat, lng)
- `price_aed_yearly`, `price_aed_monthly`, `price_unknown`
- `size_sqft`, `size_m2`, `bedrooms`, `bathrooms`
- `furnishing`
- `amenities` (chiller_free, pool, gym, pets_allowed, covered_parking, central_ac, etc.)
- `agent` (name, agency)
- `payment_cheques`, `payment_negotiable` (description text'inden regex ile)
- `regulatory.listed_days_ago`
- `market_data` (price_vs_average_pct, area_average_rent — PF priceComparisonsData'dan)

Parser: `scraper/parse.py`. Schema doğrulandı (`pageProps.propertyResult.property`).

---

## 2. Eleyici filtre (must-have)

Bu kriterleri **karşılamayanlar JSON'a girer ama** `must_have_check.all_passed=False` → render'da "Elendi" tag'i:
1. **Bölge**: Dubai Marina / Jumeirah Beach Residence (JBR) / Bluewaters Island (`ALLOWED_COMMUNITIES`)
2. Daire ≥ **70 m²**
3. ≥ **2 banyo** (1.5 = 2 sayılır, powder room dahil)
4. Pets allowed (PF amenity flag = `PA`)
5. Yıllık ≤ **90.000 AED**
6. 1 BR veya 2 BR (studio + 3BR+ ele)

---

## 3. Bina-seviyesi gerçek araştırma

### Çalışan kaynaklar (test edilmiş)

| Kaynak | URL pattern | Yöntem | Notlar |
|---|---|---|---|
| **PropertyFinder building-reviews** | `https://www.propertyfinder.ae/en/building-reviews/dubai/<community-slug>-<building-slug>.html` | WebFetch | 11+ resident review verbatim, breakdown 7 alt-puan (maintenance/staff_security/gym_pool/child_friendly/peace_and_quiet/traffic/parking) |
| **Bayut building guide** | `https://www.bayut.com/buildings/<building-slug>/` | WebFetch | Bina açıklama, amenity listesi, parking, security, pet policy |
| **Select Group (developer)** | `https://www.select-group.ae/developments/<slug>` | WebFetch | Resmi bina açıklaması, concierge/security detayı |
| **Google WebSearch** | `WebSearch` tool | tool çağrısı | Forum + blog + Q&A snippet'leri. `"<bina>" Dubai Marina resident review smell pest` gibi spesifik sorgular |
| **OSRM driving** | `https://router.project-osrm.org/route/v1/driving/{lng1},{lat1};{lng2},{lat2}?overview=false` | curl | Gerçek yol mesafesi + dk (Google ≈ %15-20 fark olabilir, OSRM trafiksiz) |
| **OSM foot routing** | `https://routing.openstreetmap.de/routed-foot/route/v1/foot/{lng1},{lat1};{lng2},{lat2}?overview=false` | curl | Gerçek yaya rotası (köprü/yaya yolu dahil) — driving'den genelde çok daha kısa |

### Çalışmadığı doğrulanan (uydurma)

| Kaynak | Sorun | Tarih |
|---|---|---|
| Reddit search/json | Bot-wall HTML interstitial — OAuth gerek | 2026-05-27 |
| ExpatForum thread fetch | HTTP 409 anti-bot | 2026-05-27 |
| Brave Search HTML scrape | HTTP 429 rate limit (IP-based, cooldown sürmüyor) | 2026-05-27 |
| Google direct curl | HTTP 200 ama JS-render, snippet boş; WebFetch consent.google.com redirect | 2026-05-27 |
| FlatReviews search endpoint | `/search?q=...` 404, sadece direkt URL çalışıyor | 2026-05-27 |
| OSRM walking on public | Driving fallback (foot profile yok) — alternatif: `routing.openstreetmap.de` | 2026-05-27 |

---

## 4. 6 kriter puanlama (0-5, kanıt zorunlu)

Her kriter `research/<...>.json` içinde:
```json
"<key>": {
  "val": <0-5 veya null>,
  "conf": "high" | "med" | "low" | "no_data",
  "evidence": [{"quote": "...", "source": "https://..."}, ...]
}
```

### Kriter ↔ kaynak eşleme (The Point Tower örneği)

| Kriter | Kaynak | Örnek puan |
|---|---|---|
| **Otopark** | PF breakdown `guest_parking` + Bayut parking text | 3.6/5 → 4 (Yüksek) |
| **Pet** | Bayut pet policy + PF amenity `PA` flag | 4 (Yüksek) |
| **Koku/böcek** | PF reviews + Google search (`ant`, `cockroach`, `smell`) | 2 (Yüksek) — "karınca + drenaj kokusu" |
| **Kurye** | Bayut concierge + Select Group 24h security + PF reviews | 4 (Orta) — concierge teyit, security karışık |
| **Canlılık** | PF reviews (konum/walkability) + bölge bilgisi (Marina/JBR/Bluewaters bilinen yüksek) | 5 (Yüksek) |
| **Demografi** | Bina-spesifik yorum (varsa) — yoksa **val=null** + Marina-geneli evidence proxy | The Point: null (bina-spesifik yok), kanıt: Marina 120 millet/British lider |

### Güven seviyesi kuralları
- **high (Yüksek)**: ≥2 bağımsız kaynak teyit, recent (<2 yıl)
- **med (Orta)**: 1-2 kaynak veya çelişkili
- **low (Düşük)**: 1 kaynak veya zayıf alıntı
- **no_data**: kanıt yok → `val=null`, render'da "—" göster

### Yasaklar
- Heuristik puan YOK ("PF amenity flag varsa otomatik 4/5" gibi keyfi mapping). Kanıt alıntısı her zaman gerek.
- Default 3/5 placeholder YOK. Yoksa null.
- Demografi'yi bölge geneli üzerinden bina-puanına dönüştürme YOK (proxy yalnız evidence olarak gösterilir).

---

## 5. Flag'ler (Türkçe + kanıt URL'i)

Her flag: `{kind: red|green, title, body, source_url}`.
- **Red**: karınca/koku, gürültü, trafik, güvenlik şikayetleri, tek-çek vb.
- **Green**: ucuz (PF priceComparisonsData), pet-friendly teyit, uzun-yaşayan sakin yorumu, kapalı otopark, chiller free vb.

**Body alıntı içerir, alıntı orijinal İngilizce'yse Türkçe çeviriyle göster, source_url tutulur** (eşi doğrulayabilir).

---

## 6. Gerçek mesafe (Mazaya BB1 → JLT)

WORK koordinatı: `25.0689, 55.1456` (Wikipedia kaynak: Mazaya Business Avenue, JLT — 25°04′08″N 55°08′44″E).

Per bina:
```bash
curl "https://router.project-osrm.org/route/v1/driving/{building_lng},{building_lat};55.1456,25.0689?overview=false"
curl "https://routing.openstreetmap.de/routed-foot/route/v1/foot/{building_lng},{building_lat};55.1456,25.0689?overview=false"
```

`research/<...>.json` içine `real_distance_to_bb1` olarak yaz:
```json
{
  "driving_source": "OSRM router.project-osrm.org",
  "driving_km": <float>, "driving_min": <float>,
  "walking_source": "OSM routing.openstreetmap.de routed-foot",
  "walking_km": <float>, "walking_min": <int>
}
```

**Yasak**: Haversine × sabit km/h tahmin (örn. kuş uçuşu × 13.3 dk/km) → bu **uydurma**. Gerçek route gerek.

---

## 7. Render (build_panel.py)

Her ilan kartı:
- Header: bina adı + furnishing tag + chiller banner (varsa)
- Score badge: amenity_score / 7 (chiller_free=+3, pool/gym/parking/pets=+1 her biri — PF amenity'lerinden, KANITLI)
- Fiyat block (yıllık + aylık + USD karşılığı, 1 USD = 3.6725 AED sabit peg)
- Mesafe section: OSRM driving km + dk · OSM foot km + dk (kaynak link'leri tooltip)
- Quick chips: ❄ Chiller Free / 💳 N çek / ✓ N green / ⚠ N red
- "Detayı göster" buton → açılır:
  - **6-criteria grid** (renkli: yeşil 4-5 / turuncu 3 / kırmızı 0-2 / gri veri yok)
    - Her hücre: score + güven chip + "Kanıt (N)" expandable (alıntı + kaynak link)
  - Amenity chips (chiller / pets / pool / gym / parking — VAR/YOK)
  - Ödeme planı (N çek veya "Belirtilmemiş")
  - Flag'ler (red/green, body içinde alıntı + kaynak)
  - Eleyici fail (rejected ise sebep)
  - PropertyFinder link
- Checkbox (sol üst): tıklayınca haritada **vurgulanır** (büyür, üst plana çıkar, animasyonlu)

Karşılaştırma tablosu / Şampiyonlar / Final verdict: **şu an kullanılmıyor** (user istemedi). Kod var ama main()'de çağrılmıyor.

---

## 8. Türkçe disiplini

Eşi İngilizce bilmiyor. Tüm UI + alıntı **Türkçe**:
- "Yüksek/Orta/Düşük/Veri yok" güven chip'leri
- Flag title + body Türkçe (alıntılar da çevrilir, orijinal kaynak URL'i sağlanır)
- "Kanıt (N)" / "Detayı göster" / "Mazaya BB1 (iş, JLT)" vb.

---

## 9. Yayın

Caddyfile (`/etc/caddy/Caddyfile`) altında borsabeyin.com → `/dubai/*` handle:
```
handle /dubai/* {
    uri strip_prefix /dubai
    root * /home/borsa/projects/dubai-search/homes/frontend
    try_files {path} {path}/ /index.html
    file_server
}
```
Public, no auth. Build sonrası `sudo systemctl reload caddy` gerek değil — file_server statik HTML.

**Cache-bust**: `<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">` HEAD içinde — browser her seferinde yeni HTML alır.

---

## 10. Yapma yasakları — özet

1. ❌ Heuristik 0-5 puan (kanıt yoksa null)
2. ❌ Walk/drive süresi sabit km/h ile tahmin (OSRM/OSM gerek)
3. ❌ Haversine "kuş uçuşu × 2 dk" → "gerçek dk" sahteciliği
4. ❌ Auto-verdict ("Önerim: ...") gerçek puanlara dayanmadan
5. ❌ Salik tahmini per-card (route-spesifik, panel-level note)
6. ❌ "Bu kaynak ücretsiz/açık" iddiası TEST ETMEDEN (feedback_verify_before_promise)
7. ❌ İngilizce UI/alıntı (eşi okuyamaz)
8. ❌ `rm` ile silme (Kural #9 archive_file.sh)

---

## 11. Şu anki durum (2026-05-27 23:55)

- **Yayında**: tek ilan The Point Tower (89191997) ile pilot
  - URL: https://borsabeyin.com/dubai/
  - 5/6 kriter gerçek araştırma + alıntı + kaynak (Demografi null, Marina-geneli proxy)
  - OSRM driving 5.83 km / 8.8 dk + OSM walking 2.32 km / 31 dk
  - 7 flag (3 red + 4 green, hepsi quote + source)
  - Türkçe
- **Cache'de var ama henüz research yapılmamış**: 86 diğer bina (152 ilan)
  - data/raw'da HTML'ler hazır
  - parse edildi
  - WebSearch + WebFetch ile her bina için research yapılması bekliyor
- **Sonraki adım** (user yön verince):
  - a) Tek ilan üzerinde iyileştirmeler (user'ın point'leri)
  - b) Diğer 86 binaya scale et (her bina için WebSearch + WebFetch + score + flag)
  - c) Yeni bina tipleri / kriterler eklenmesi

---

**Son güncelleme:** 2026-05-27 23:55 (The Point Tower pilot tamamlandı, workflow dökümante edildi)
