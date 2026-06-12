# PropertyFinder Dubai Scraper — Tam Detaylı Görev Tanımı

> Bu dosya Claude Code'a verilecek bir görev tanımıdır. Tüm bağlamı, kriterleri, teknik detayları, edge case'leri ve örnek çıktıları içerir. Lütfen baştan sona oku, sonra başla.

---

## 📌 BÖLÜM 1: KİM İÇİN VE NEDEN

### Kullanıcı kim?

Ben bir BI Manager'ım, Eylül 2026'da Türkiye'den Dubai'ye iş için taşınıyorum. Eşim ve 3 kedimle birlikte. Şu anda Mayıs 2026, yani yaklaşık 4 ayım var ev bulmaya. Bu süre içinde PropertyFinder.ae üzerinden düzenli olarak yeni ilanları takip edip değerlendirmem gerekiyor.

### Neden bu scraper'a ihtiyacım var?

PropertyFinder'da benim arama kriterimle **şu anda 368 ilan** var. Bu sayı her hafta değişiyor — yeni ilanlar çıkıyor, eskileri kiralanıp kalkıyor. Tek tek 368 ilana bakmak fiziksel olarak imkansız. Üstelik:

1. **Claude.ai üzerindeki ana sohbet asistanım** (bu prompt'u sana hazırlayan) PropertyFinder'ın arama URL'ini doğrudan çekemiyor çünkü PropertyFinder'ın `robots.txt` dosyası bu URL'i engelliyor.
2. Detay sayfaları açık ama tek tek link verip her birini ona çektirmek de yavaş.
3. Bu yüzden senin (Claude Code) Playwright ile gerçek bir browser'da, benim oturum bilgilerimle scraping yapmanı istiyorum.

### Bu scraper'ın sonuçları nereye gidecek?

Senden çıkacak `listings.json` dosyasını Claude.ai'deki ana asistanıma vereceğim. O her ilan için derinlemesine araştırma yapacak: bina yorumları (Google, Reddit, expat forumlar), koku/böcek şikayetleri, kurye politikası, mahalle demografisi, koordinatlar vs. Sonra her ilanı puanlayıp interaktif bir karşılaştırma paneline ekleyecek.

Yani senin görevin **kaba veri toplama**, onun görevi **derinlemesine analiz**. İş bölümü net.

---

## 📌 BÖLÜM 2: BENİM PROFİLİM VE KRİTERLERİM

Bu bilgileri anlamak senin için kritik çünkü hangi ilanı eleyeceğine karar verirken bu profile bakacaksın.

### Demografik bilgi

- **Çift olarak yaşayacağız:** Ben + eşim (Türk vatandaşı, çalışmıyor şu an)
- **3 kedi var:** Hepsi yetişkin, kısırlaştırılmış, iç mekan kedileri. Purina yiyor, bentonit kum kullanıyorlar. Bu çok önemli çünkü "pet allowance" benim için zorunlu kriter.
- **Araba durumu:** Şu an Türkiye'deyim, arabam yok. Dubai'de banka kredisi ile araba alacağım (3-5 yıllık kredi). Yani ilk birkaç ay metro/taksi kullanacağım.

### Mali durum

- **Aylık net maaş:** $8.000 (yaklaşık 29.380 AED)
- **Kira tavanım:** 90.000 AED/yıl maksimum. Esnek aralık 80.000-90.000 AED arası. **Bunun üstündeki ilanları gösterme**, ama 80-90k arasında olanları öncelikle göster.
- **Cebimde olan birikim:** Taşınma için yaklaşık 50.000 AED nakit. Yani **birden çok çek ile ödeyebileceğim daireler** (4-6-12 çek) benim için 1 çekten çok daha cazip. Ama bunu eleme kriteri yapma, sadece veri olarak topla.

### İş yerim (mesafe için kritik)

- **Adres:** Mazaya Business Avenue, BB1 veya BB2 bloğu, Business Bay, Dubai
- **Koordinat:** Yaklaşık 25.1860°N, 55.2603°E
- **Not:** Mazaya Business Avenue 4 bloktan oluşan bir kompleks (AA1, AA2, BB1, BB2). Hepsi birbirine yakın, BB1 ve BB2 yan yana, AA1 ve AA2 de yan yana. Mesafe hesaplarken bu noktayı referans al.

---

## 📌 BÖLÜM 3: ELEYİCİ (MUST-HAVE) KRİTERLER

Bu kriterleri **karşılamayan ilanları JSON çıktısına KOYMA**. Ama elenenlerin sayılarını özet raporda belirt ki kaç ilanın hangi kriterden elendiğini göreyim.

### Kriter 1: Daire büyüklüğü ≥ 70 m²

**Neden:** 3 kedi + çift için 1+1 dairede 70 m² altı çok küçük. Kediler stres yaşar.

**Detay:**
- PropertyFinder genelde "sqft" (square feet) kullanıyor, bazen m² veriyor
- Dönüşüm formülü: `m² = sqft × 0.092903`
- 70 m² = yaklaşık **753 sqft**
- Eşik değer olarak **750 sqft** veya **70 m²** kullan (ikisi de geçerli)
- **Edge case:** Eğer ilanda "size" bilgisi hiç yoksa, **eleme**, JSON'a koy ama `size_unknown: true` flag'i ekle. İnsan kontrolü gerekiyor.

### Kriter 2: Minimum 2 banyo

**Neden:** Eşim ve ben için 1 banyo, kedilerin kumu için 1 banyo (toplam 3 kediye 1 kum lazım, en az 2 olması ideal ama mininum 1 ayrı banyo).

**Detay:**
- "1 bathroom + powder room" = **2 banyo sayılır** (powder room küçük tuvalet demek, ama kedi kumu için yeterli)
- "1 bathroom" = elenir
- "2 bathrooms" veya daha fazlası = geçer
- **Edge case:** Bazı ilanlar "1.5 bathroom" diyor. Bu = 1 tam + 1 powder = 2 banyo say.

### Kriter 3: Pets Allowed (Evcil hayvan izni)

**Neden:** 3 kedi var, bina pet-friendly değilse imkansız.

**Detay:** Bu bilgi PropertyFinder'da iki yerde olabilir:

1. **Amenities listesinde:** "Pet-Friendly Building", "Pets Allowed", "Pet Friendly" gibi chip'ler aranır
2. **Description metninde:** "pets allowed", "pet-friendly", "cats and dogs welcome" gibi ifadeler

**Önemli nüans:** PropertyFinder'da "Pet-Friendly Building" çoğu zaman BİNANIN izin verdiğini gösterir, ama dairenin sahibi yine de "benim eşyalı dairemde kedi olmaz" diyebilir. Bu bilgiyi senin tespit etmen mümkün değil, sonraki aşamada (görüşme sırasında) öğrenilir. Şimdilik sadece **bina seviyesinde pet-friendly mi** ona bak.

Eğer bu kriter yoksa = **ELE**.
Eğer "no pets" veya "no animals" yazıyorsa = **ELE**.

### Kriter 4: Yıllık fiyat ≤ 90.000 AED

**Detay:**
- Sayfada "90,000 AED yearly" gibi gösterilir
- Virgülü kaldır, integer'a çevir
- **90.000 dahil** (≤, < değil)
- **Edge case:** Bazı ilanlar "Price on application" diyor (fiyat saklı). Bu ilanları elerken bir kez sahip kişiye sormak isteyebilirim. Bu yüzden JSON'a koy ama `price_unknown: true` flag'i ekle.

### Kriter 5: 1 BR veya 2 BR

**Detay:**
- Studio = ele
- 1 BR = geçer
- 2 BR = geçer
- 3 BR ve üzeri = ele

**Neden 2 BR'a da bakıyorum:** Bazen 2+1 daireler fiyat olarak 1+1 ile aynı veya çok az fark ediyor. Daha fazla alan + ekstra oda = çalışma odası veya kediler için ekstra alan.

---

## 📌 BÖLÜM 4: TOPLAMAN GEREKEN VERİLER (Eleyici değil, sadece veri)

Bunlar elemeye girmiyor, JSON'a yazılacak. Sonraki aşamadaki puanlamada kullanılacak.

### 4.1 Temel kimlik bilgileri

```
listing_id          : PropertyFinder'ın iç ID'si (URL'in sonundaki sayı, örn. 89191997)
listing_url         : İlanın tam URL'i (https://www.propertyfinder.ae/en/plp/rent/...)
scraped_at          : Bu ilanı çektiğin timestamp (ISO 8601 formatında, örn. "2026-05-27T17:23:45Z")
```

### 4.2 Lokasyon bilgileri

```
building_name       : Bina/tower adı, örn. "The Point Tower", "Marina Crown", "Bay Central"
                      Bazı ilanlarda bina adı net değil. Description'dan veya başlıktan çıkar.
                      Örnek: "Apartment for rent in The Point, Dubai Marina" → building = "The Point"
community           : Ana mahalle. PropertyFinder breadcrumb'ında genelde var.
                      Örnekler: "Dubai Marina", "Business Bay", "JLT", "JVC", "Downtown Dubai",
                      "Al Furjan", "Dubai Hills Estate", "Damac Hills", "Arabian Ranches"
sub_area            : Mikro lokasyon, varsa. Örn. "Marina Walk", "JLT Cluster T".
address_full        : Tam adres metni (örn. "The Point, Dubai Marina, Dubai")
```

### 4.3 Fiyat bilgileri

```
price_aed_yearly    : Yıllık fiyat (integer, AED). Virgülsüz.
price_aed_monthly   : Aylık fiyat = price_aed_yearly / 12 (float, 2 decimal)
price_unknown       : Boolean. True = fiyat "on application" yazıyor.
```

### 4.4 Fiziksel özellikler

```
size_sqft           : Sayfada belirtilen sqft (float). Yoksa null.
size_m2             : sqft × 0.092903 ile hesapla (float, 2 decimal). Yoksa null.
size_unknown        : Boolean. True = ilanda hiç size yok.
bedrooms            : Integer. 1 veya 2.
bathrooms           : Float. 1, 2, 2.5 olabilir. Powder room varsa +1 say.
```

### 4.5 Mobilya durumu

```
furnishing          : String. Değerler:
                      - "furnished" → tamamen eşyalı (mobilya + beyaz eşya)
                      - "unfurnished" → tamamen boş
                      - "partial" → semi-furnished, kısmen eşyalı (örn. sadece beyaz eşya)
                      - "unknown" → ilanda belirsiz

Tespit ipuçları:
- "Fully Furnished" / "Furnished" → furnished
- "Unfurnished" → unfurnished
- "Semi-furnished" / "Partly furnished" / "Kitchen appliances only" → partial
- Description'da "furnished" geçmiyor ama kitchen appliances varsa → partial
```

### 4.6 Ödeme planı

```
payment_cheques     : Kaç çek ile ödeme. Integer veya null.
                      Description metnini tara, şu ifadeleri ara:
                      - "1 cheque" / "single cheque" / "yearly cheque" → 1
                      - "2 cheques" / "bi-annual" → 2
                      - "4 cheques" / "quarterly" → 4
                      - "6 cheques" → 6
                      - "12 cheques" / "monthly" → 12
                      - Birden çok değer varsa (örn. "1-4 cheques negotiable") → en yüksek olanı al

payment_negotiable  : Boolean. True = "negotiable" veya "flexible" yazıyor.
```

### 4.7 Amenities (her biri true/false/null)

`null` = ilanda bu bilgi yok, varsayım yapma.

```
amenities: {
  chiller_free          : ÇOK ÖNEMLİ. Aşağıda detaylı açıklama var.
  pool                  : "Swimming Pool" veya "Shared Pool" amenity'si varsa true
  gym                   : "Gym" veya "Fully Equipped Gym" amenity'si varsa true
  central_ac            : "Central A/C" veya "Central AC" varsa true
  covered_parking       : "Covered Parking" veya "Underground Parking" varsa true
  balcony               : "Balcony" varsa true
  pets_allowed          : Yukarıda detaylı, eleyici kriter olarak da var
  built_in_wardrobes    : "Built in Wardrobes" varsa true
  kitchen_appliances    : "Kitchen Appliances" varsa true
  security_24_7         : "24/7 Security" veya "Security" varsa true
  concierge             : "Concierge" varsa true
  shared_pool           : "Shared Pool" — bazen ayrı tutulur
  private_pool          : "Private Pool" — premium ilanlarda
  maid_room             : "Maid Room" varsa true
}
```

### 4.8 Chiller Free tespiti (kritik!)

**Bu çok önemli bir alan, yanlış tespit yapma. Detaylı bilgi:**

"Chiller" = Dubai'de merkezi soğutma sistemi (district cooling). Genelde Empower veya Tabreed firması sağlar. Aylık 600-1500 AED arası ekstra fatura demek (yazın daha yüksek).

"Chiller-free" = Bina merkezi soğutma yerine bireysel klima kullanıyor, elektrik DEWA faturasına dahil. Kira'da ek soğutma ücreti yok.

**Tespit yöntemleri (sırayla dene, biri yakalanırsa true):**

1. Description metninde tam kelime arama (büyük-küçük harf duyarsız):
   - "chiller free" → true
   - "chiller-free" → true
   - "free cooling" → true
   - "free chiller" → true
   - "no chiller" → true
   - "no district cooling" → true
   - "DEWA only" (chiller bağlamında) → true

2. Amenity listesinde:
   - "Chiller Free" chip'i varsa → true

3. Eğer hiçbiri yoksa: **`chiller_free: false`** (Dubai default'u district cooling'dir)

**Edge case:** Bazen ilan "Chiller included in rent" diyor. Bu chiller-free DEĞİL, sadece chiller maliyetini ev sahibi karşılıyor demek. Yine de chiller var bina seviyesinde. Bu durumda:
- `chiller_free: false`
- `chiller_paid_by_landlord: true` (ekstra alan ekle)

### 4.9 Müsaitlik tarihi

```
available_from      : Daire ne zaman boşalıyor. ISO 8601 format (YYYY-MM-DD).
                      Örn. "3 Feb 2027" → "2027-02-03"
                      "Available Now" → bugünün tarihi
                      "Immediately" → bugünün tarihi
                      Belirtilmemişse → null
```

**Benim için önemli:** Eylül 2026'da Dubai'de olacağım. Yani **Eylül 2026'dan sonra müsait olan ilanlar** uygun. Çok ileri tarihli (örn. Şubat 2027) ilanlar elenmez ama bilgi olsun.

### 4.10 İletişim bilgileri

```
agent: {
  name              : Acente adı (örn. "Ulugbek Rakhimberdiev")
  agency            : Şirket adı (örn. "Chelsea Properties L.L.C")
  phone             : Telefon (varsa)
  whatsapp          : WhatsApp linki (varsa)
  languages         : Konuştuğu diller (varsa, örn. ["English", "Russian"])
  is_super_agent    : Boolean. PropertyFinder'da "SuperAgent" rozeti varsa true.
}
```

### 4.11 Açıklama ve görseller

```
description_full    : İlanın TAM description metni. Bunu sonraki aşamada
                      anahtar kelime analizi için kullanacağım. Kısaltma yapma.
                      Newline karakterleri \n olarak korunsun.

images: [
  "URL1",
  "URL2",
  ...
]                   : İlanın fotoğraf URL'leri. İlk 3-5 tane yeter.
```

### 4.12 Regülasyon bilgileri (Dubai özel)

```
regulatory: {
  reference         : İlan referansı (örn. "chelsea-2638")
  listed_days_ago   : Kaç gün önce listelendi (integer). "13 days ago" → 13
  broker_license    : Acente lisans numarası
  agency_license    : Şirket lisans numarası
  zone_name         : Dubai'nin emlak bölgesi (örn. "Marsa Dubai")
  dld_permit        : DLD permit numarası (Dubai Land Department)
}
```

### 4.13 Bina seviyesinde yorumlar (varsa)

PropertyFinder'da binanın altında "Score Breakdown" ve kullanıcı yorumları var. Bunları da çek:

```
building_rating: {
  overall_score     : 4.0/5 gibi float
  reviews_count     : Yorum sayısı
  breakdown: {
    child_friendly  : float
    guest_parking   : float
    gym_pool        : float
    maintenance     : float
    peace_and_quiet : float
    staff_security  : float
    traffic_access  : float
  }
}

building_reviews: [
  {
    rating          : 5.0
    author          : "ALEXANDRE"
    text            : "Super staff, great location..."
    date_relative   : "almost 2 years ago"
  },
  ... // ilk 10 yorum yeter
]
```

### 4.14 Karşılaştırma ve trend verileri (varsa)

PropertyFinder bazen "Prices & trends" bölümünde benzer dairelerin kira/satış geçmişini gösterir:

```
market_data: {
  price_vs_average_pct  : Float. Örn. -21 (ortalamadan %21 ucuz)
  size_vs_average_pct   : Float. Örn. -7 (ortalamadan %7 küçük)
  area_average_rent     : Integer (AED). Örn. 114495
  area_average_size_sqft: Integer
}

recent_rental_transactions: [
  {
    date            : "2026-05-17"
    rent_aed_yearly : 90000
    size_sqft       : 799
  },
  ... // ilk 5 işlem yeter
]
```

---

## 📌 BÖLÜM 5: KAYNAK URL VE TARAMA STRATEJİSİ

### Ana arama URL'i

```
https://www.propertyfinder.ae/en/search?l=50&c=2&bdr[]=1&bdr[]=2&pt=90000&fu=0&rp=y&am[]=PA&ob=pd
```

**URL parametrelerinin anlamı:**

| Parametre | Değer | Anlam |
|-----------|-------|-------|
| `l` | 50 | Lokasyon kodu = Dubai |
| `c` | 2 | Category = Residential rent |
| `bdr[]` | 1, 2 | Bedrooms 1 veya 2 |
| `pt` | 90000 | Price To (max) = 90,000 AED |
| `fu` | 0 | Furnished filter = any |
| `rp` | y | Rent Period = yearly |
| `am[]` | PA | Amenities = Pets Allowed |
| `ob` | pd | Order By = Posted Date descending (en yeni önce) |

### Sayfalama

PropertyFinder sayfa başına ~25 ilan gösterir. 368 ilan ≈ 15 sayfa.

Sayfa geçişi URL'e `&page=2`, `&page=3` şeklinde eklenir.

**Ama dikkat:** Bazı sayfalar dinamik olarak yüklenebilir (infinite scroll). O zaman sayfanın altına scroll yapman gerekir. Önce sayfalama linklerini ara, yoksa scroll mantığına geç.

### Önemli uyarı: robots.txt

PropertyFinder'ın bot koruması var. `robots.txt` dosyası arama sayfalarını engelliyor olabilir. Ama biz **gerçek browser** ile gidiyoruz (Playwright + Chromium) ve **kullanıcının oturum bilgileriyle** girdiğimiz için bu engeli aşıyoruz. Yine de:

- Çok hızlı git me, rate limit var
- Her sayfa arası 2-4 saniye **random** bekle
- Her 10 sayfada bir 30-60 saniye dur
- Eğer Cloudflare CAPTCHA veya "Access Denied" ekranı görürsen DURMA, ekrandaki captcha'yı **bana manuel çözmem için 60 saniye bekle**

---

## 📌 BÖLÜM 6: TEKNİK GEREKSİNİMLER

### Programlama dili

**Python** (öneri). Sebepleri:
- Playwright Python binding'i çok stabil
- JSON işleme native
- Pandas ile sonradan analiz kolay

Alternatif: TypeScript/Node.js — eğer kullanıcı tercih ediyorsa.

### Kütüphaneler

```bash
pip install playwright beautifulsoup4 lxml python-dateutil
playwright install chromium
```

### Browser stratejisi: User'ın mevcut Chrome'una bağlan

**Neden:** PropertyFinder bot detection çalıştırıyor. Sıfırdan headless Chromium açarsan yakalanırsın. Bunun yerine **kullanıcının zaten açık olan Chrome browser'ına** bağlan.

**Kullanıcının yapması gereken (bunu kullanıcıya söyle):**

#### macOS için:
```bash
# Mevcut Chrome'ları kapat (önemli!)
killall "Google Chrome"

# Chrome'u remote debugging port'u ile başlat
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/chrome-debug-profile"
```

#### Linux için:
```bash
google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/chrome-debug-profile"
```

#### Windows için (PowerShell):
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 `
  --user-data-dir="$env:USERPROFILE\chrome-debug-profile"
```

Bu Chrome'da kullanıcı normalce PropertyFinder'a girer, gerekirse login olur. **Sonra senin script'in bu Chrome'a bağlanır.**

### Python'da bağlanma

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    # Mevcut Chrome'a bağlan
    browser = p.chromium.connect_over_cdp("http://localhost:9222")

    # Mevcut context'i al (kullanıcının cookie'leri, oturumu vs.)
    contexts = browser.contexts
    if not contexts:
        raise Exception("Chrome'da hiç tab yok. Bir tab aç ve tekrar dene.")

    context = contexts[0]

    # Yeni tab aç (mevcut tab'leri rahatsız etmemek için)
    page = context.new_page()

    # Buradan itibaren normal Playwright kullanımı
    page.goto("https://www.propertyfinder.ae/en/search?...")
    # ...
```

### Anti-detection önlemleri

1. **User-Agent** — Playwright zaten Chrome user-agent'ı kullanır, bağlandığında değiştirme
2. **Viewport** — Normal kullanıcı viewport'u (1920×1080 veya 1440×900)
3. **Random bekleme** — `page.wait_for_timeout(random.randint(2000, 4000))`
4. **Mouse hareketi** — Tıklamadan önce hover et: `page.locator(...).hover(); page.wait_for_timeout(300)`
5. **Scroll** — Sayfa açıldığında doğal scroll yap (yavaşça aşağı), tüm içerik yüklensin

---

## 📌 BÖLÜM 7: İŞ AKIŞI (Adım Adım)

### Adım 0: Hazırlık

1. Kullanıcıya Chrome'u remote debug modda başlatması için talimat ver (yukarıdaki komutlar)
2. Kullanıcı Chrome'u açtığında, PropertyFinder.ae'ye girmesini iste (gerekirse login)
3. Senin script'ini başlatmadan önce kullanıcının "hazır" demesini bekle

### Adım 1: Tek bir test ilanı çek

**Tam taramaya başlamadan önce, doğru çalıştığını test et:**

```
Test URL: https://www.propertyfinder.ae/en/plp/rent/apartment-for-rent-dubai-dubai-marina-the-point-89191997.html
```

Bu URL'i aç, tüm verileri çıkar, JSON olarak ekrana bas. Kullanıcı (ben) bakıp doğru parse ediyor musun karar verir. Eksik veya hatalı alan varsa düzelt.

**Önemli:** Bu adımı atlama, BIR test yap. 368 ilan tarayıp yanlış format çıkarsa hepsi boşa gider.

### Adım 2: Liste sayfalarını gez

Test başarılıysa, arama URL'inden başla:

```python
page.goto("https://www.propertyfinder.ae/en/search?l=50&c=2&bdr[]=1&bdr[]=2&pt=90000&fu=0&rp=y&am[]=PA&ob=pd")
```

Her sayfa için:
1. Sayfayı yükle, networkidle bekle
2. Sayfayı aşağı scroll et (lazy loading varsa)
3. Tüm ilan kartlarının **detay sayfası URL'lerini** topla
4. Hızlı eleme yap: liste sayfasındaki fiyat, sqft, banyo bilgileriyle must-have kontrol et (detay sayfasını gereksiz açma)
5. Bir sonraki sayfaya git

Toplam URL listesi ~150-200 olabilir (must-have'i geçenler).

### Adım 3: Detay sayfalarını tek tek aç

Her URL için:
1. Sayfayı aç
2. networkidle bekle
3. Tüm veriyi çıkar (BÖLÜM 4'teki tüm alanlar)
4. JSON'a ekle
5. Sayfayı kapat (memory için)
6. 2-4 saniye bekle (random)

Her 25 ilan sonra bir checkpoint kaydet (geçici JSON dosyasına yaz) ki crash olursa baştan başlamayalım.

### Adım 4: JSON dosyasına yaz

Tarama bittiğinde final `listings.json` dosyasını oluştur. Format aşağıda.

### Adım 5: Özet rapor

Konsola özet bas:

```
═══════════════════════════════════════════
✅ PROPERTYFINDER TARAMA RAPORU
═══════════════════════════════════════════
📅 Tarih: 2026-05-27 18:30:42 UTC
🔗 Kaynak URL: https://www.propertyfinder.ae/en/search?...
⏱️  Süre: 34 dakika 12 saniye

📊 İSTATİSTİKLER:
   Toplam taranan ilan      : 368
   Must-have geçen          : 47
   Elenen                   : 321
   Tarama hatası            : 0

❌ ELEME NEDENLERİ:
   Daire < 70 m² (753 sqft) : 142
   Banyo < 2                : 89
   Pet allowed değil        : 67
   Fiyat > 90.000 AED       : 23

📁 ÇIKTI DOSYALARI:
   listings.json            : 47 ilan
   failed.json              : 0 ilan
   summary.txt              : Bu rapor

🎯 ÖNERİLENLER (En yeni 10 ilan):
   1. The Point Tower, Dubai Marina - 90,000 AED
   2. Marina Crown, Dubai Marina - 85,000 AED
   ...
═══════════════════════════════════════════
```

---

## 📌 BÖLÜM 8: JSON ÇIKTI FORMATI (TAM ŞABLON)

```json
{
  "metadata": {
    "scrape_date": "2026-05-27T18:30:42Z",
    "source_url": "https://www.propertyfinder.ae/en/search?l=50&c=2&bdr[]=1&bdr[]=2&pt=90000&fu=0&rp=y&am[]=PA&ob=pd",
    "duration_seconds": 2052,
    "scraper_version": "1.0",
    "user_profile": {
      "name": "Dubai relocation Sep 2026",
      "work_location": "Mazaya BB1/BB2, Business Bay",
      "must_haves": {
        "min_size_m2": 70,
        "min_bathrooms": 2,
        "pets_allowed": true,
        "max_price_aed": 90000,
        "bedrooms": [1, 2]
      }
    }
  },

  "statistics": {
    "total_scanned": 368,
    "passed_must_have": 47,
    "filtered_out": 321,
    "scrape_errors": 0,
    "filter_breakdown": {
      "size_too_small": 142,
      "insufficient_bathrooms": 89,
      "no_pet_allowance": 67,
      "price_too_high": 23
    }
  },

  "listings": [
    {
      "listing_id": "89191997",
      "listing_url": "https://www.propertyfinder.ae/en/plp/rent/apartment-for-rent-dubai-dubai-marina-the-point-89191997.html",
      "scraped_at": "2026-05-27T18:01:23Z",

      "building_name": "The Point Tower",
      "community": "Dubai Marina",
      "sub_area": null,
      "address_full": "The Point, Dubai Marina, Dubai",

      "price_aed_yearly": 90000,
      "price_aed_monthly": 7500.00,
      "price_unknown": false,

      "size_sqft": 800,
      "size_m2": 74.32,
      "size_unknown": false,
      "bedrooms": 1,
      "bathrooms": 2,

      "furnishing": "furnished",
      "payment_cheques": null,
      "payment_negotiable": false,

      "available_from": "2027-02-03",

      "amenities": {
        "chiller_free": false,
        "chiller_paid_by_landlord": false,
        "pool": true,
        "gym": true,
        "central_ac": true,
        "covered_parking": true,
        "balcony": true,
        "pets_allowed": true,
        "built_in_wardrobes": true,
        "kitchen_appliances": true,
        "security_24_7": true,
        "concierge": true,
        "shared_pool": true,
        "private_pool": false,
        "maid_room": false
      },

      "agent": {
        "name": "Ulugbek Rakhimberdiev",
        "agency": "CHELSEA PROPERTIES L.L.C",
        "phone": null,
        "whatsapp": null,
        "languages": ["English", "Russian", "Uzbek"],
        "is_super_agent": true
      },

      "description_full": "Chelsea Properties is delighted to present this fully furnished 1-bedroom apartment in The Point Tower, Dubai Marina—offering comfortable waterfront living in a prime location just moments from JBR Beach and Marina Walk.\n\nUnit Highlights:\n• 1 Bedroom\n• 1 Bathroom + Powder Room\n• Fully Furnished\n...",

      "images": [
        "https://static.shared.propertyfinder.ae/media/images/listing/.../668x452.jpg",
        "https://static.shared.propertyfinder.ae/media/images/listing/.../668x452.jpg"
      ],

      "regulatory": {
        "reference": "chelsea-2638",
        "listed_days_ago": 13,
        "broker_license": "41896",
        "agency_license": "52769",
        "zone_name": "Marsa Dubai",
        "dld_permit": "89191997"
      },

      "building_rating": {
        "overall_score": 4.0,
        "reviews_count": 11,
        "breakdown": {
          "child_friendly": 4.2,
          "guest_parking": 3.6,
          "gym_pool": 4.4,
          "maintenance": 4.3,
          "peace_and_quiet": 3.7,
          "staff_security": 4.5,
          "traffic_access": 3.6
        }
      },

      "building_reviews": [
        {
          "rating": 5.0,
          "author": "ALEXANDRE",
          "text": "Super staff, great location. Nice gym and view. Perfect to be near beach and all commodities",
          "date_relative": "almost 2 years ago"
        }
      ],

      "market_data": {
        "price_vs_average_pct": -21,
        "size_vs_average_pct": -7,
        "area_average_rent": 114495,
        "area_average_size_sqft": 856
      },

      "recent_rental_transactions": [
        {
          "date": "2026-05-17",
          "rent_aed_yearly": 90000,
          "size_sqft": 799
        }
      ],

      "must_have_check": {
        "size_min_70m2": true,
        "min_2_bathrooms": true,
        "pets_allowed": true,
        "max_90k_aed": true,
        "br_1_or_2": true,
        "all_passed": true
      }
    }
  ]
}
```

---

## 📌 BÖLÜM 9: HATA YÖNETİMİ

### Genel kural

**Bir ilan hatası verirse, scraping'i durdurma.** O ilanı `failed.json` dosyasına yaz, devam et. Sonradan o ilanı manuel inceleyebilirim.

```python
try:
    listing_data = scrape_listing(url)
    listings.append(listing_data)
except Exception as e:
    failed.append({
        "url": url,
        "error": str(e),
        "error_type": type(e).__name__,
        "timestamp": datetime.utcnow().isoformat()
    })
    continue
```

### Spesifik durumlar

#### 1. Cloudflare CAPTCHA çıkarsa

```python
if page.locator("text=Verify you are human").is_visible():
    print("⚠️  CAPTCHA detected. Manuel çöz ve Enter'a bas.")
    input()  # User çözer, Enter'a basar
    # Devam et
```

#### 2. Sayfa yüklenemezse (timeout)

3 kez tekrar dene, sonra atla.

```python
for attempt in range(3):
    try:
        page.goto(url, timeout=30000, wait_until="networkidle")
        break
    except TimeoutError:
        if attempt == 2:
            raise
        page.wait_for_timeout(5000)
```

#### 3. Eleman bulunamazsa

Kritik olmayan alanlar için `null` koy, devam et. Kritik alanlar (fiyat, m², banyo) yoksa ilanı `failed.json`'a at.

```python
def safe_get_text(page, selector, default=None):
    try:
        return page.locator(selector).inner_text(timeout=2000).strip()
    except:
        return default
```

#### 4. Rate limit gelirse (HTTP 429 veya benzer)

5 dakika bekle, devam et. Hala devam ederse 15 dakika bekle. Hala olmuyorsa scraping'i durdur.

---

## 📌 BÖLÜM 10: DOSYA YAPISI

Senin oluşturacağın dosyalar:

```
proje_klasoru/
├── scraper.py              # Ana script
├── listings.json           # Sonuçlar
├── failed.json             # Hata alanlar
├── summary.txt             # Özet rapor
├── checkpoints/            # Geçici kayıt (her 25 ilan)
│   ├── checkpoint_001.json
│   └── ...
└── logs/
    └── scrape_2026-05-27.log
```

### Log dosyası formatı

```
[2026-05-27 18:00:01] INFO  - Chrome bağlantısı başarılı (port 9222)
[2026-05-27 18:00:02] INFO  - Test ilanı çekiliyor: 89191997
[2026-05-27 18:00:08] INFO  - Test başarılı. Tam tarama başlıyor.
[2026-05-27 18:00:09] INFO  - Sayfa 1/15 yükleniyor
[2026-05-27 18:00:14] INFO  - Sayfa 1: 25 ilan bulundu
[2026-05-27 18:00:14] INFO  - Liste filtreleme: 25 → 18 (7 elendi)
[2026-05-27 18:00:15] INFO  - Detay sayfası: 89191997
[2026-05-27 18:00:21] SUCCESS - 89191997: 800 sqft, 2 banyo, 90k AED, pets ✓
...
[2026-05-27 18:35:47] INFO  - Tarama tamamlandı.
```

---

## 📌 BÖLÜM 11: ŞIMDI NASIL BAŞLAYACAĞIZ

### Önce benimle konuş

Aşağıdaki soruların cevabını ver, ondan sonra koda başla:

1. **OS:** macOS / Linux / Windows hangisindesin? (Chrome başlatma komutu için)
2. **Python sürümü:** `python --version` çıktısı nedir?
3. **Playwright kurulu mu?** Eğer değilse kur ve hazır olduğunu söyle.
4. **Tahmini süre:** 368 ilan için ne kadar süreceğini hesapla ve bana söyle. Eğer çok uzunsa (>2 saat) bir öneri sun.
5. **Test ilanı:** Önce sadece test ilanını çekip JSON'u bana göster. Onayımı al, sonra tam tarama başlat.

### Yapma listesi (önce kafadan plan)

Kod yazmadan önce şu maddeleri kafanda doğrulamış olarak başla:
- [ ] Chrome remote debug bağlantısı çalışıyor
- [ ] Test ilanı tam parse ediliyor
- [ ] Tüm alanlar BÖLÜM 4'teki format ile uyumlu
- [ ] Eleme mantığı doğru (BÖLÜM 3)
- [ ] Hata yönetimi kurulu (BÖLÜM 9)
- [ ] Checkpoint sistemi var (crash recovery)
- [ ] Log yazılıyor

---

## 📌 BÖLÜM 12: BAŞARI KRİTERLERİ

İş bittiğinde aşağıdakilerin hepsi elimde olmalı:

1. ✅ `listings.json` — must-have'i geçen tüm ilanlar (tahmin: 30-60 ilan)
2. ✅ `failed.json` — hata alanlar (umarım 0)
3. ✅ `summary.txt` — özet rapor
4. ✅ Konsola basılmış özet (Bölüm 7 Adım 5)
5. ✅ `logs/scrape_*.log` — detay log dosyası

### Kalite kontrolü (ben yapacağım)

Sen bittiğinde, ben listing'ten rastgele 3-5 tanesini PropertyFinder'da kontrol edeceğim. Doğru parse ettiğini doğrularsam, ana asistana JSON'u veririm. Yanlış varsa düzelt.

---

## 📌 BÖLÜM 13: YASAL VE ETİK NOT

PropertyFinder bir ticari platform. Bu scraping kişisel kullanım içindir (ev arıyorum). Hiçbir veriyi yeniden yayınlamayacağım veya satmayacağım. Sadece kendi karar verme sürecim için topluyorum.

Rate limit'lere saygı göster, agresif scraping yapma, siteye zarar verme. Hız önemli değil, doğruluk önemli.

---

## SON SÖZ

Bu prompt baya uzun, biliyorum. Ama 368 ilan demek 30 saatlik manuel iş demek. Bunu otomatize etmek 5-10 dakikalık script ile yapılabilir. Her detay önemli çünkü bu veri sonradan başka bir AI tarafından kullanılacak ve format hatalı olursa zaman kaybı olur.

Sorularını sor, bağlamı tam anla, sonra başla. Acelem yok, **kaliteli iş** istiyorum.

Hadi başlayalım. 🚀
