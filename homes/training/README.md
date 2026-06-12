# Dubai Ev Arama Projesi

> Eylül 2026 Dubai taşınması için ev arama projesi dosyaları.

---

## 📁 Klasör İçeriği

### 📄 Dokümanlar

#### `propertyfinder_scraper_prompt.md` (32 KB, 870 satır)
Claude Code'a verilecek tam detaylı scraping prompt'u.
**Kullanım:** Claude Code'u proje klasöründe başlat, bu dosyayı oku ve görevi başlat.

#### `sohbet-ozeti-son-bolum.md` (16 KB, 424 satır)
Şu ana kadar yapılan tüm konuşmaların özeti — kararlar, kriterler, dosya listesi, sıradaki adımlar.
**Kullanım:** Yeni bir sohbet açtığında veya Claude Code'a bağlam vermek istediğinde kullan.

---

### 🌐 HTML Paneller

#### `dubai-ev-panel-v10.html` (19 KB) — **ANA PANEL**
The Point Tower ilanı eklenmiş tam karşılaştırma paneli.
**İçerir:**
- İnteraktif harita (Leaflet)
- İş yeri + bina pin'leri
- Eleyici kriterler banner'ı
- ⓘ Bilgi butonu (puanlama açıklaması)
- The Point Tower tam değerlendirmesi (skor 22/35)
- Yıllık + aylık fiyat (AED + USD)
- 6 kriter puanları + güven seviyeleri
- Amenities (Chiller Free, Pool, GYM)
- Kırmızı/yeşil bayraklar
- Önerim metni + PropertyFinder linki

**Kullanım:**
1. Bu dosyayı çift tıklayarak browser'da aç
2. Eşinle paylaşmak için → `app.netlify.com/drop`'a sürükle bırak, public link al

#### `dubai-ev-panel-artifact.html` (15 KB)
Aynı panelin daha temiz, sadeleştirilmiş versiyonu. v10 ile aynı içerik.

#### `karsilastirma-prototip.html` (14 KB) — **KARŞILAŞTIRMA MODU ÖRNEĞİ**
3 binayı yan yana karşılaştırma modunun prototipi.
**İçerir:**
- 4 özet kart (en yüksek skor, en ucuz, işe en yakın, chiller free)
- Yan yana karşılaştırma tablosu (5 bölüm)
- Şampiyonlar paneli (8 kategori)
- Final öneri metni

**Önemli:** Marina Crown ve Bay Central **uydurma binalar**, sadece tasarımı göstermek için. The Point Tower gerçek.

#### `dubai-ev-karsilastirma.html` (15 KB)
Projenin ilk versiyonu (boş şablon, henüz ilan eklenmemişti). Arşiv amaçlı.

---

## 🎯 Sıradaki Adımlar

### Adım 1: Claude Code ile scraping
```bash
cd ~/projeler/dubai-ev
# Bu klasörü kopyala
claude
# Konuşmada:
> propertyfinder_scraper_prompt.md dosyasını oku ve görevi yap
```

### Adım 2: JSON çıktısını ana sohbete getir
Çıkan `listings.json` dosyasını bu sohbete yapıştır veya yükle.

### Adım 3: Her ilan tek tek araştırılır
Ana asistan her bina için:
- Google + Reddit + expat forum yorumları araştırır
- Koku/böcek/kurye/demografi puanları verir
- Koordinat teyit eder
- Panele ekler

### Adım 4: Final shortlist
30-50 ilan değerlendirildikten sonra top 10-15 seçilir, gezilmeye gidilir.

---

## 📊 Hızlı Referans

### Kriterler

**Eleyici (must-have):**
- ≥ 70 m²
- ≥ 2 banyo
- Pet allowance (3 kedi)

**Puanlama (0-5, toplam 30):**
1. Otopark
2. Pet
3. Koku/böcek
4. Kurye
5. Canlılık
6. Demografi

**Amenities (+5 puan, toplam 35):**
- Chiller Free: +3
- Pool: +1
- GYM: +1

**Ödeme tie-breaker:**
- 6+ çek: +3
- 4 çek: +2
- 2 çek: +1
- 1 çek: 0

### Bütçe (90k AED kira senaryosu)

| Senaryo | Aylık masraf | Buffer |
|---|---|---|
| En iyi | ~$5.000 | ~$3.000 |
| Gerçekçi | ~$6.500 | ~$1.500 |
| En kötü | ~$7.210 | ~$790 |

### Hidden Dubai costs
- Housing Fee: 5% kira (DEWA bill)
- Ejari: 220 AED/yıl
- DEWA deposit: 2.000 AED (iade)
- Salik (Marina): ~300 AED/ay (BB için ~0)
- Broker fee: 5% + KDV (bir kerelik)
- Depozito: 5% (boş) / 10% (eşyalı)
- UAE ehliyet: ~1.500 AED bir kerelik

### Kur
**1 USD = 3.6725 AED** (sabit peg)

---

## 🚨 Bilinmesi Gerekenler

1. **Liste sayfaları** PropertyFinder bot erişimine kapalı (robots.txt) — bu yüzden Claude Code gerekli
2. **Detay sayfaları** ana asistan tarafından okunabiliyor — tek tek link verince çalışıyor
3. **Artifact Publish özelliği** bu sohbet ortamında çalışmıyor — Netlify Drop kullanılıyor
4. **Eylül 2026'a kadar** ~3.5 ay süre var

---

## 📞 İletişim Notları

The Point Tower ilanındaki acente:
- **Ulugbek Rakhimberdiev** (Chelsea Properties L.L.C)
- Diller: English, Russian, Uzbek
- WhatsApp/Call seçenekleri PropertyFinder ilanında var

---

**Proje son güncelleme:** 27 Mayıs 2026
**Klasör versiyonu:** v1.0
