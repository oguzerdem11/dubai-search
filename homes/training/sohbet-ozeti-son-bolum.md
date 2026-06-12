# Dubai Ev Arama Projesi — Sohbet Özeti (Son Bölüm)

> Bu doküman, sohbetin son bölümünü kapsar: PropertyFinder scraping seçeneklerinin araştırılması, Claude Code için detaylı prompt hazırlığı, karşılaştırma modu prototipinin tasarlanması ve artifact paylaşımı konusundaki sınırların netleştirilmesi.

---

## 📌 BÖLÜM 1: Genel Bağlam (Hatırlatma)

### Kullanıcı profili
- **BI Manager**, Eylül 2026'da Türkiye'den Dubai'ye taşınacak
- Eşi (çalışmıyor, sponsor olarak sigortalanacak) + 3 kedi
- Maaş $8.000/ay, kira tavanı 90.000 AED/yıl (esnek 80-90k aralığı)
- İş yeri: Mazaya Business Avenue BB1/BB2, Business Bay (koord: 25.1860°N, 55.2603°E)
- Araba Dubai'de kredi ile alınacak

### Mevcut durum
- Eylül 2026'a yaklaşık 4 ay var
- PropertyFinder.ae'de kriterlere uyan **368 ilan** mevcut
- Manuel olarak 368 ilana bakmak imkansız
- Otomasyon gerekli

---

## 📌 BÖLÜM 2: PropertyFinder Scraping — Olasılıkların Araştırılması

### Test edilen yöntemler ve sonuçları

#### 2.1 Doğrudan web_fetch denemesi (BAŞARISIZ)

Filtreli arama URL'i:
```
https://www.propertyfinder.ae/en/search?l=50&c=2&bdr[]=1&bdr[]=2&pt=90000&fu=0&rp=y&am[]=PA&ob=pd
```

**Sonuç:** `ROBOTS_DISALLOWED` hatası — PropertyFinder'ın robots.txt dosyası arama URL'lerini bot erişimine kapatıyor. Bu URL bu sohbetten çekilemez.

#### 2.2 Detay sayfası denemesi (BAŞARILI ✅)

Tek ilan URL'i:
```
https://www.propertyfinder.ae/en/plp/rent/apartment-for-rent-dubai-dubai-marina-the-point-89191997.html
```

**Sonuç:** Çalıştı. Tüm veri çekildi (fiyat, m², banyo, amenities, yorumlar, benzer satış/kira geçmişi).

**Net durum:**
- ❌ Liste/arama sayfaları (`/search?...`) → kapalı
- ✅ Detay sayfaları (`/plp/rent/...`) → açık

#### 2.3 Claude'un farklı ürünleri araştırması

Kullanıcı "Cowork ya da Code ile yapılabilir mi" diye sordu, araştırıldı:

##### Claude Code (kullanıcının tercihi — geliştirici olduğu için)
- Terminal tabanlı agentic coding tool
- Playwright ile gerçek browser kontrol edebilir
- Mevcut Chrome session'ına bağlanabilir (CDP — Chrome DevTools Protocol port 9222)
- robots.txt'yi aşar çünkü gerçek browser olarak görünür
- **Kullanıcının seçtiği yöntem bu**

##### Claude in Chrome (alternatif)
- Chrome eklentisi, yan panel
- Pro plan kullanıcıları Haiku 4.5 ile sınırlı, Max+ planlar Opus 4.7 dahil model seçebiliyor
- Kullanıcının Chrome session'ını kullanır (login state korunur)
- Shortcut/workflow özelliği ile zamanlanmış otomasyon yapılabilir

##### Cowork (üçüncü seçenek)
- Masaüstü uygulaması, doğal dilde konuşma
- Browser automation + Excel/PowerPoint çıktı üretme
- Bir workshop örneğinde 33 konuşmacı verisi 8-9 dakikada çekildi

### İş bölümü kararı

| Görev | Yapan |
|---|---|
| PropertyFinder'dan ilan listesi scraping | **Claude Code** (kullanıcının makinesinde) |
| Veriyi JSON olarak yapılandırma | **Claude Code** |
| Bina yorumu araştırması (Google, Reddit, expat forumlar) | **Ana asistan** (bu sohbet, Opus 4.7) |
| Demografi/koku/böcek analizi | **Ana asistan** |
| Koordinat teyidi + harita pin'i | **Ana asistan** |
| Skor + panel güncelleme | **Ana asistan** |
| Final kıyaslama ve öneri | **Ana asistan** |

---

## 📌 BÖLÜM 3: Claude Code İçin Detaylı Prompt

### Üretilen dosya
**Dosya adı:** `propertyfinder_scraper_prompt.md`
**Boyut:** 870 satır, ~32 KB
**Konum:** `/mnt/user-data/outputs/propertyfinder_scraper_prompt.md`

### Prompt'un yapısı (13 ana bölüm)

1. **Kim için ve neden** — Kullanıcı profili, scraper'ın amacı, çıktının nereye gideceği
2. **Profil ve kriterler** — Demografi, mali durum, iş yeri detayı
3. **Eleyici (must-have) kriterler** — Her biri için açıklama + edge case'ler:
   - Min 70 m² (= ~753 sqft, dönüşüm formülü dahil)
   - Min 2 banyo (1 + powder room = 2 sayılır)
   - Pet allowance (Amenities + description'da arama)
   - Yıllık ≤ 90.000 AED
   - 1 BR veya 2 BR
4. **Toplanacak veriler** — 14 alt başlık, her birinde net field tanımları
5. **Kaynak URL ve tarama stratejisi** — URL parametreleri tablosu, pagination mantığı
6. **Teknik gereksinimler** — Python kütüphaneleri, macOS/Linux/Windows için ayrı Chrome komutları, CDP bağlantı kodu
7. **İş akışı** — Adım adım (test ilanı → liste tarama → detay tarama → JSON yazma → özet rapor)
8. **JSON çıktı formatı** — Tam şablon (The Point Tower verisiyle doldurulmuş)
9. **Hata yönetimi** — CAPTCHA, timeout, eleman yok, rate limit için kod örnekleri
10. **Dosya yapısı** — listings.json, failed.json, summary.txt, checkpoints/, logs/
11. **Başlamadan önce sorular** — OS, Python sürümü, Playwright kurulu mu, tahmini süre, test ilanı onayı
12. **Başarı kriterleri** — İş bittiğinde elinde olması gerekenler
13. **Yasal ve etik not** — Kişisel kullanım, rate limit'e saygı

### Önemli teknik detaylar (prompt'ta yer alan)

#### Chrome remote debugging başlatma

**macOS:**
```bash
killall "Google Chrome"
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/chrome-debug-profile"
```

**Linux:**
```bash
google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/chrome-debug-profile"
```

**Windows:**
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 `
  --user-data-dir="$env:USERPROFILE\chrome-debug-profile"
```

#### Playwright bağlantı

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://localhost:9222")
    contexts = browser.contexts
    if not contexts:
        raise Exception("Chrome'da hiç tab yok.")
    context = contexts[0]
    page = context.new_page()
    page.goto("https://www.propertyfinder.ae/en/search?...")
```

#### Anti-detection önlemleri
- User-Agent değiştirme (Playwright default'u korunur)
- 1920×1080 viewport
- 2-4 saniye random bekleme
- Her 10 sayfada 30-60 sn dur
- Cloudflare CAPTCHA gelirse manuel çözüm için 60 sn bekle

#### Hata yönetimi felsefesi
- Bir ilan hata verirse durma, `failed.json`'a yaz, devam et
- 3 kez timeout'ta atla
- Eleman yoksa kritik olmayanlar `null`, kritikler ilanı failed yapsın
- HTTP 429 → 5 dk bekle, hala olmuyorsa dur

### JSON çıktı şeması (özet)

Her listing için toplanan alanlar:
- `listing_id`, `listing_url`, `scraped_at`
- `building_name`, `community`, `sub_area`, `address_full`
- `price_aed_yearly`, `price_aed_monthly`, `price_unknown`
- `size_sqft`, `size_m2`, `bedrooms`, `bathrooms`
- `furnishing`, `payment_cheques`, `payment_negotiable`
- `available_from`
- `amenities` (15 alt alan: chiller_free, pool, gym, central_ac, covered_parking, balcony, pets_allowed, vs.)
- `agent` (name, agency, phone, whatsapp, languages, is_super_agent)
- `description_full`, `images`
- `regulatory` (reference, listed_days_ago, broker_license, agency_license, zone_name, dld_permit)
- `building_rating` (overall_score, reviews_count, breakdown)
- `building_reviews` (ilk 10 yorum)
- `market_data` (price_vs_average_pct, area_average_rent)
- `recent_rental_transactions` (ilk 5 işlem)
- `must_have_check` (her kriterin pass/fail durumu)

---

## 📌 BÖLÜM 4: Karşılaştırma Modu Prototipi

### Kararlar

**Görünüm tercihi:**
- 10+ ilan için → **"Hepsi kart (kaydırmalı liste)"** seçildi
- Karşılaştırma modu istendi → "nasıl olacağını görmem lazım" denildi
- Prototip yapıldı

### Prototip tasarımı

**Konum:** `/mnt/user-data/outputs/karsilastirma-prototip.html`

### Tasarım yapısı

#### Üst kısım: 4 özet kart
- En yüksek skor → Marina Crown (27/35)
- En ucuz → Marina Crown (85k AED)
- İşe en yakın → Bay Central (8 dk)
- Chiller free → Sadece Marina Crown

#### Orta kısım: Karşılaştırma tablosu

5 ana bölüm halinde:

**1. Genel**
- Toplam skor, yıllık fiyat, aylık (USD), daire boyutu, banyo

**2. Mesafe**
- BB1 (araba), BB1 (yürüme)

**3. Puanlar (0-5)**
- Otopark, Pet, Koku/böcek, Kurye, Canlılık, Demografi

**4. Olanaklar**
- Chiller Free, Pool, GYM (her biri VAR/YOK chip'i)

**5. Diğer**
- Ödeme planı, Furnishing, Salik tahmini

**Görsel özellikler:**
- Her satırda kazanan **yeşil tonlu arka plan + sağda ⭐**
- Kaybedenler **soluk gri**
- Kazanan hücreler `font-weight: 500` ile vurgulanır

#### Alt kısım: Şampiyonlar paneli

8 kategoride kazanan binayı tek bakışta gösteren grid:
- Toplam skor, Fiyat, Alan, İş mesafesi, Chiller free, Canlılık, Koku/böcek, Ödeme

#### En altta: Final öneri kutusu

Yeşil arka plan üzerinde detaylı tavsiye metni:
- Hangi bina öneriliyor
- Kaç kategoride şampiyon
- Hangi kategorilerde geride
- Tasarruf hesabı
- Eylem önerisi ("önce şuna git gör")

### Uydurma örnek binalar (sadece tasarımı göstermek için)

| Bina | Skor | Fiyat | m² | Lokasyon |
|---|---|---|---|---|
| The Point Tower | 22/35 | 90k AED | 74 m² | Dubai Marina (gerçek) |
| Marina Crown | 27/35 | 85k AED | 78 m² | Dubai Marina (uydurma) |
| Bay Central | 24/35 | 88k AED | 72 m² | Business Bay (uydurma) |

Marina Crown ve Bay Central **gerçek değil**, sadece karşılaştırma modunun nasıl görüneceğini göstermek için. Gerçek scraping sonuçlarıyla bu yapı otomatik dolacak.

---

## 📌 BÖLÜM 5: Artifact Paylaşımı Konusundaki Sorun

### Yaşanan kafa karışıklığı

Kullanıcı paneli eşiyle paylaşmak istedi. "Publish" butonu önerildi. Kullanıcı **"sadece Download var, Publish yok"** dedi. Birkaç tur çözüm denendi.

### Tespit edilen sorun

Bu sohbette üretilen panellerin **hiçbiri gerçek "claude.ai artifact" değildi**. Üç tip içerik üretildi:

1. **`visualize:show_widget` çıktıları** → Sohbet içinde inline gösteriliyor, Publish butonu yok
2. **`/mnt/user-data/outputs/` altında HTML dosyaları** → Download butonu var, Publish butonu yok
3. **Gerçek artifact** → Bu sohbet ortamında üretilemiyor (tool seti uygun değil)

### Olası sebepler (kesin değil)

- Projects içinde olunduğu için bazı özellikler kapalı olabilir
- Tool seti farklı bir mod kullanıyor olabilir
- Hesap planına göre değişebilir

### Net durum

**Bu sohbette canlı paylaşılabilir link üretilemiyor.** Çözüm yolları:

#### Çözüm 1: Netlify Drop (önerilen)

1. HTML dosyasını indir (Download)
2. `app.netlify.com/drop` adresine git (hesap açma yok)
3. Dosyayı sürükle bırak
4. Anonim public link al (`random-name.netlify.app`)
5. Eşine veya istediğin kişiye yolla
6. Güncelleme için: yeni dosyayı aynı yere bırak, link otomatik güncellenir

**Avantajları:**
- Ücretsiz, hesap gerekmez
- Tam kontrol kullanıcıda
- HTTPS otomatik
- Link kalıcı

**Dezavantajı:**
- Manuel yükleme (1 dakika)

#### Çözüm 2: Yeni sohbet açmak (Projects DIŞINDA)

Normal claude.ai sohbetinde (Projects'e koymadan) artifact üretmeyi denemek. Publish butonu çıkabilir, ama bu garanti değil — deneyene kadar bilinmez.

### Üretilen final dosyalar

| Dosya | Konum | Açıklama |
|---|---|---|
| `propertyfinder_scraper_prompt.md` | `/mnt/user-data/outputs/` | Claude Code için 870 satırlık scraping prompt'u |
| `dubai-ev-panel-v10.html` | `/mnt/user-data/outputs/` | Tam panel, The Point Tower ilanlı, haritalı |
| `dubai-ev-panel-artifact.html` | `/mnt/user-data/outputs/` | Aynı panelin "artifact niyetli" versiyonu (yine de Publish yok) |
| `karsilastirma-prototip.html` | `/mnt/user-data/outputs/` | 3 binalı karşılaştırma modu prototipi |

---

## 📌 BÖLÜM 6: Şu Anki Durum ve Sıradaki Adımlar

### ✅ Tamamlanan

- [x] PropertyFinder erişim sınırları test edildi
- [x] Detay sayfası fetch'in çalıştığı doğrulandı
- [x] Claude Code için detaylı prompt yazıldı (870 satır)
- [x] The Point Tower ilanı tam değerlendirildi (skor 22/35)
- [x] Bütçe hesaplayıcısı (interaktif slider'lı) üretildi
- [x] Karşılaştırma modu prototipi tasarlandı
- [x] Hidden Dubai costs hafızaya eklendi
- [x] Lifestyle bütçesi (6.500 AED) hafızaya eklendi

### ⏳ Bekleyen

- [ ] Kullanıcı Claude Code ile scraping çalıştıracak
- [ ] JSON çıktısı bu sohbete getirilecek
- [ ] Her ilan tek tek araştırılıp panel güncellenecek
- [ ] Karşılaştırma modunun final panele entegrasyonu (kullanıcı onayı bekliyor)
- [ ] Eylül 2026'a kadar haftalık takip

### 🚨 Çözülemeyen sorunlar

- **Artifact Publish özelliği bu sohbette mevcut değil** — Netlify Drop kullanılacak
- **Liste sayfaları (PropertyFinder)** bot erişimine kapalı — Claude Code ile aşılacak

---

## 📌 BÖLÜM 7: Kullanıcının Bilmesi Gereken Pratik Bilgiler

### AED/USD kuru
- Sabit peg: **1 USD = 3.6725 AED**
- BAE Merkez Bankası tarafından dolara sabitlenmiş

### Dönüşüm formülleri
- **m² ↔ sqft:** `m² = sqft × 0.092903`
- 70 m² = ~753 sqft
- 800 sqft = ~74 m²

### Hidden Dubai costs (yıllık 90k kira için)
- **Housing Fee:** Kiranın %5'i, DEWA faturasına eklenir = ~375 AED/ay
- **Ejari:** Kira sözleşmesi kaydı = 220 AED/yıl
- **DEWA depozito:** 2.000 AED (iade edilir)
- **Salik:** Marina/JLT'de yaşıyorsan otoyol geçişleri = ~300 AED/ay; Business Bay'de ~0
- **Broker fee:** Kira × %5 + %5 KDV (bir kerelik)
- **Security deposit:** %5 (boş daire) / %10 (eşyalı daire)
- **UAE driver license:** TR ehliyeti dönüşümü ~1.500 AED bir kerelik
- **Car registration:** 590 AED/yıl

### En kötü senaryo bütçesi (90k kira + chiller + her şey max)
- Toplam aylık masraf: ~26.475 AED ($7.210)
- Aylık buffer: **$790**
- Yıllık birikim potansiyeli: ~$9.480

### En iyi senaryo bütçesi (80k kira + minimum lifestyle)
- Aylık buffer: **~$3.000+**
- Yıllık birikim: ~$36.000

---

## 📌 BÖLÜM 8: Karar Verme Kriterleri (Hatırlatma)

### Eleyici (must-have)
1. Min 70 m²
2. Min 2 banyo
3. Pet allowance (3 kedi)

### Puanlama (her biri 0-5, toplam 30)
1. **Otopark** — kapalı/açık, müsaitlik
2. **Pet** — bina + sahibe seviyesinde
3. **Koku/böcek** — yorumlardan
4. **Kurye** — politika, erişim
5. **Canlılık** — kafe/restoran/market yürüme mesafesi
6. **Demografi** — Avrupalı tercih, Hint/Pakistan ağırlığından kaçınma

### Amenities (0-5, ana skora dahil, toplam 35)
- Chiller Free: **+3** (özel vurgu, yıllık ~10-18k AED tasarruf)
- Pool: +1
- GYM: +1

### Tie-breaker (ödeme planı)
- 6+ çek: +3
- 4 çek: +2
- 2 çek: +1
- 1 çek: 0

### Güven seviyesi (her puanın yanında)
- **Yüksek:** Birden çok kaynaktan teyit (PropertyFinder + Bayut + yorumlar)
- **Orta:** Birkaç yorum, eski olabilir
- **Düşük:** Az veri

---

## 📌 SONUÇ

Bu projenin şu anki aşaması: **scraping aşamasına geçiş hazır.**

Kullanıcı `propertyfinder_scraper_prompt.md` dosyasını Claude Code'a verecek. Çıkacak `listings.json` dosyası bu sohbete getirilecek. Sonraki aşama, JSON'daki her ilanın derinlemesine araştırılması ve panele eklenmesi.

Karşılaştırma modunun final panele entegrasyonu, kullanıcı onayı sonrasında yapılacak (10+ ilan birikince anlamlı olacak).

Artifact paylaşımı için Netlify Drop iş akışı kabul edildi.

---

**Doküman tarihi:** 27 Mayıs 2026
**Versiyon:** Sohbet özeti v1.0
**Sonraki güncelleme:** JSON scraping çıktısı geldiğinde
