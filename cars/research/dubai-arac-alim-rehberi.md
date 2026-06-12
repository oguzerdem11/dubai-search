# Dubai'de Araba Alım Rehberi — Dikkat Edilecekler + Maliyetler + Finansman

> Oğuz + Hüm için, Eylül 2026 Dubai taşınması bağlamında. Kaynaklar metin içinde linklenmiştir. Rakamlar 2026 başı itibariyledir; resmi ücretler RTA tarifesine göre değişebilir.

---

## 1. Alırken dikkat edilecekler (tuzaklar)

### 1.1 GCC Spec şart — American/import spec'ten kaçın
UAE piyasası **re-export, kazalı-tamir, sel hasarlı ithal araçlarla** dolu; bunlar düşük fiyatla cazip görünür ama gizli sorunlar taşır. **GCC Specs** (Körfez'e özel üretim) araçlar UAE iklimine (aşırı sıcak) göre yapılmıştır: daha güçlü soğutma, doğru klima, garanti/servis uyumu. **American/Canadian/Korean spec** araçlar daha ucuzdur ama: bayi garantisi geçmez, ikinci el değeri düşer, bazı parçalar uyumsuz, klima/radyatör sıcağa zorlanır. **Kural: regional_specs = GCC.** (Panelde GCC filtresi default açık.)

### 1.2 "Export only" tuzağı — UAE'de plakalanamaz
dubicars verisinde çok sayıda ilan `can_be_exported` / başlıkta "export only / available for export" taşıyor. Bunlar **ihracat için** listelenmiştir; UAE'de yerel tescil/plaka almak zor veya imkânsızdır, günlük kullanıma uygun değildir. Genelde anormal ucuzdurlar — ucuzluğun sebebi budur. **Panelde "export" ilanları işaretlenip uyarı verilir.**

### 1.3 Araç geçmişi (VIN sorgusu)
17 haneli VIN'i satıcıdan iste. VIN vermekten kaçınan satıcı = kırmızı bayrak. RTA portalı veya geçmiş raporu servisleriyle (ör. CarFax benzeri) **kaza, salvage (pert), sel kaydı** kontrol et.

### 1.4 Üstünde kredi/borç olan araç
Araç üzerinde ödenmemiş banka kredisi (mortgage) varsa devir yapılamaz. Devir öncesi aracın borçsuz (clear) olduğu RTA'da doğrulanmalı.

### 1.5 Kaza/boya kontrolü (fiziksel)
- Kapı/kaput/bagaj **boşlukları eşit mi** — düzensiz boşluk = geçmiş kaza + kötü onarım.
- **Mıknatıs testi:** beze sarılı mıknatıs çelik panellere yapışmıyorsa → macun (bondo) ile dolgu, altında hasar gizli.
- Panel renk tonu farkı, lastik/conta üzerinde **fazla boya (overspray)**.

### 1.6 Lastik & süspansiyon
Lastik diş derinliği, **düzensiz aşınma** (rot/süspansiyon sorunu = pahalı). Lastik yan duvarındaki **4 haneli DOT kodu**: 5-6 yaşından eski lastik güvenlik riski.

### 1.7 RTA muayenesinde sık kalma sebepleri
1.6mm altı lastik diş, aşınmış fren balatası, emisyon aşımı, çalışmayan far/stop/sinyal, hasarlı süspansiyon.

### 1.8 Profesyonel satın-alma öncesi muayene (PPI) — neredeyse şart
Bağımsız ekspere **PPI (Pre-Purchase Inspection)** yaptır: 150+ nokta mekanik/elektrik/kaporta kontrolü. Maliyet ~**AED 299–600**. İthal/kazalı/sel araç dolu bir piyasada on binlerce dirhem kurtarabilir.

---

## 2. Sahip olma maliyetleri (TCO kalemleri)

### Tek seferlik (alımda)
| Kalem | Tutar (AED) | Not |
|---|---|---|
| **VAT %5** | fiyatın %5'i | Yeni/bayi araçta. İkinci el bireysel satışta genelde yok (marj şeması) |
| **Mülkiyet devri** | ~400–480 | Devir + plaka + bilgi ücreti dahil |
| **Zorunlu muayene** | ~170–200 | 3 yaşından küçük araçta gerekmeyebilir |
| **PPI (önerilen)** | ~299–600 | Bağımsız ekspertiz |
| **İlk tescil/plaka** | ~420 | Yeni araç için |

### Yıllık (tekrar eden)
| Kalem | Tutar | Not |
|---|---|---|
| **Comprehensive sigorta** | araç değerinin **~%3–5'i / yıl** | Marka/model/yaş/sürücü geçmişine göre. Spor/lüks daha yüksek |
| **Tescil yenileme** | ~420 / yıl | Muayene + yenileme |
| **Salik (geçiş ücreti)** | ~200–400 / ay | Rotaya göre. JLT–iş arası geçiş sayısı belirler. Haziran 2026'dan itibaren Salik'e %5 VAT |
| **Yakıt** | km'ye göre | UAE benzin nispeten ucuz; EV'de şarj çok daha düşük |
| **Bakım/servis** | modele göre | Alman/lüks pahalı; Japon/Kore ekonomik |

> **TCO mantığı:** Toplam ilk yıl maliyeti = ilan fiyatı + tek seferlikler + 1 yıl tekrar edenler. Panelde tüm parametreler ayarlanabilir (sigorta %, yıllık km, Salik, yakıt fiyatı).

---

## 3. Finansman (kredi) hesabı — UAE flat-rate

UAE araç kredileri **flat rate** (sabit oran) ile hesaplanır, APR değil:

- **Peşinat:** min %20 (Merkez Bankası LTV %80 kuralı). Kalan = anapara.
- **Flat faiz:** ~%2–5 / yıl (bankaya göre).
- **Vade:** 12–60 ay (max 5 yıl).
- **Formül:**
  - Toplam faiz = anapara × flat_oran × yıl
  - Toplam geri ödeme = anapara + toplam faiz
  - **Aylık taksit = toplam geri ödeme / ay sayısı**
- **Örnek:** 80.000 anapara, %4 flat, 5 yıl → faiz = 80.000×0.04×5 = 16.000; toplam = 96.000; aylık = 96.000/60 = **1.600 AED**.
- Not: flat %3 ≈ APR %5.6 (gerçek maliyet flat orandan yüksektir, kıyas için).

> Panelde: peşinat % + flat faiz + vade gir → her araç için aylık taksit + toplam faiz gösterilir.

---

## Kaynaklar
- Used car inspection checklist Dubai 2026 — Arabity (https://arabityonline.com/used-car-inspection-dubai-secrets/)
- RTA vehicle inspection guide — First Choice Cars (https://www.firstchoicecars.com/blog/rta-vehicle-testing-guide-dubai)
- Car ownership costs Dubai — YallaMotor (https://www.yallamotor.com/news/hidden-costs-of-owning-a-car-in-dubai-2025-53519)
- Vehicle ownership transfer fees UAE — Shory (https://www.shory.com/car-insurance/blog/how-to-transfer-vehicle-ownership/)
- VAT on cars UAE 2026 — First Choice Cars (https://www.firstchoicecars.com/blog/vat-guide-for-car-buyers-uae)
- Car registration Dubai — MyBayut (https://www.bayut.com/mybayut/car-registration-dubai-guide/)
- UAE car loan calculator — yallacompare (https://yallacompare.com/uae/en/car-loan-calculator/)
