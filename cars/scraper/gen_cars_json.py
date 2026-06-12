#!/usr/bin/env python3
"""listings.json (zenginleştirilmiş) -> dashboard cars.json.
Her araç: 10-kriter skor (dashboard sırası) + kriter açıklamaları + kısa otomatik yorum + foto.
Curated (elle yazılmış) yorumlar CURATED ile override edilir."""
import json, statistics, re
from collections import defaultdict

SRC = '/home/borsa/projects/dubai-search/cars/data/listings.json'
OUT = '/home/borsa/projects/dubai-search/cars/data/cars.json'
DEALERS_F = '/home/borsa/projects/dubai-search/cars/data/dealers.json'
EXCLUDE_BODY = {'Pick Up Truck', 'Truck', 'Bus', 'Bike'}

try:
    DEALERS = json.load(open(DEALERS_F, encoding='utf-8'))
except FileNotFoundError:
    DEALERS = {}

CHANNEL_TR = {
    'official': 'Resmi distribütör',
    'corporate': 'Kurumsal 2.el platformu',
    'independent': 'Bağımsız bayi',
    'gray': 'Gri pazar / ihracat odaklı',
    'private': 'Bireysel satıcı',
    'unknown': "Web'de doğrulanamadı",
}

RESALE = {'Toyota':10,'Lexus':10,'Honda':9,'Mazda':8,'Suzuki':8,'Mitsubishi':8,'Kia':8,'Hyundai':8,'Nissan':8,'Porsche':6,'Mercedes-Benz':5,'BMW':4,'Audi':4,'Land Rover':4,'Ford':6,'Chevrolet':5,'Volkswagen':5,'MG':6,'BYD':6,'Chery':4,'Omoda':4,'Jaecoo':4,'Geely':4,'Changan':3,'GAC':3,'Jetour':2,'BAIC':2,'Hongqi':0,'Peugeot':4,'Renault':4,'Mahindra':3}
SERVICE = {'Toyota':10,'Lexus':10,'Nissan':10,'Kia':10,'Honda':9,'Mitsubishi':9,'Hyundai':9,'Mazda':8,'Suzuki':8,'Mercedes-Benz':8,'BMW':8,'Audi':7,'Land Rover':6,'Ford':7,'Chevrolet':7,'Volkswagen':6,'MG':8,'BYD':8,'Omoda':8,'Jaecoo':8,'Chery':6,'Jetour':6,'Geely':6,'Changan':5,'GAC':5,'BAIC':4,'Hongqi':4}
DEP = {10:'%25-30',9:'%30-35',8:'%35-40',6:'%40-45',5:'~%45',4:'%45-55',3:'%50-60',2:'%55-65',0:'%65+'}
FUEL_TR = {'Petrol':'Benzin','Electric':'EV','Diesel':'Dizel','Hybrid':'Hybrid','PHEV':'PHEV','REEV':'PHEV'}

# Elle yazılmış derin yorumlar (id -> alanlar). Diğerleri otomatik.
CURATED = {
  '956603': {
    'scores': [6, 9, 10, 5, 9, 8, 10, 8, 4, 3],
    'advice': "Bu araç senin 3 yıllık ufkun için listenin en güvenli resale tercihi: Toyota UAE'de değerini en iyi koruyan marka, 3 yıl sonra Dubai'den ayrılırken kolayca ve az zararla satarsın. 6.100 km neredeyse sıfır — ilk yılın hızlı değer kaybını başkası yemiş, fiyatı (69.000 AED) da makul. İki zayıf noktası: (1) Fabrika garantisi sadece ~12 ay kalmış, sen 3 yıl tutacağın için son 2 yıl garantisiz kalırsın — extended warranty fiyatını sor. (2) İlanda 'servis geçmişi yok' yazıyor; 6.000 km'lik araçta bile en az bir bakım kaydı olmalı, VIN alıp Al-Futtaim Toyota'da geçmişi mutlaka sorgulat. Satıcı MotorX bağımsız bayi, resmi CPO değil; resmi CPO'dan alsaydın kalan garanti + sertifikalı geçmiş gelir, skor 85+ olurdu. Donanım sade (base XL): ADAS ve otomatik klima yok.",
    'explanations': [
      "MotorX Group — bağımsız bayi. Al-Futtaim Toyota'nın resmi CPO'su değil; resmi kanal olsaydı 9-10 olurdu.",
      "GCC spec ✓. İlanda 'can be exported' ibaresi var, o yüzden tam 10 değil; gri alan, eleme sebebi değil.",
      "6.100 km / 2024 = yılda ~3.000 km. Çok düşük ama 1 yıllık araçta makul. Tampering için yaşı yok.",
      "Sadece ~12 ay fabrika garantisi kalmış. 3 yıl tutarsan son 2 yıl garantisiz — extended warranty sor.",
      "Toyota = UAE resale kralı. 3 yılda yalnızca ~%25-30 değer kaybı; listedeki en güçlü, satması en kolay.",
      "69.000 AED, benzer Corolla Cross medyanının hafif altında — iyi fiyat, 'şüpheli ucuz' değil.",
      "Toyota / Al-Futtaim — UAE'nin en yaygın servis ağı, parça yerel stokta. Türkiye'deki parça korkusu burada yok.",
      "Kompakt SUV/crossover, Sportage boyutuna yakın — kullanım tipine uygun. 5 koltuk.",
      "Base XL trim: ADAS, 360 kamera, otomatik klima yok — donanım sade. Resale'i pek etkilemez ama konfor düşük.",
      "İlanda 'servis geçmişi: Yok'. 6K km'de bile kayıt olmalı — VIN al → RTA cert (AED 50) + Al-Futtaim sorgusu şart."
    ],
    'questions': [
      "Garanti tam olarak hangi tarihe/km'ye kadar? Extended warranty alınabilir mi, fiyatı?",
      "VIN ver → Al-Futtaim Toyota'da servis kaydı + garanti durumu sorgulat",
      "Servis geçmişi neden 'yok'? 6.000 km'de ilk bakım yapıldı mı?",
      "6.100 km neden bu kadar düşük? Showroom demo mu, filo dönüşü mü?",
      "RTA Vehicle Status Certificate — kazasız mı, kaç sahip?",
      "Bağımsız Toyota uzmanı (AAA/Carzaty) inspection için izin var mı?"
    ]
  }
}


def rt(m, k, d):
    return m.get(k, d)


def score_car(c, med):
    age = max(0, 2026 - (c.get('year') or 2026))
    scores = [0]*10
    exps = ['']*10
    vetoes = []
    seller = c.get('seller') or '?'
    # 0 Satıcı kanalı (web-doğrulanmış — dealers.json)
    sid = str(c.get('seller_id')) if c.get('seller_id') is not None else None
    dv = DEALERS.get(sid) if sid else None
    if dv:
        scores[0] = dv['trust']
        ch = CHANNEL_TR.get(dv['channel'], dv['channel'])
        note = (dv.get('note') or '').strip()
        rating = dv.get('rating') or 'bulunamadı'
        src = dv.get('source') or 'bulunamadı'
        tag = ', güven {0}/10'.format(dv['trust']) if dv['channel'] != 'unknown' else ' (web araması yapıldı, kayıt bulunamadı — güven {0}/10 varsayıldı)'.format(dv['trust'])
        exps[0] = f"{seller} — {ch}{tag}. {note} Reyting: {rating}. Kaynak: {src}"
    elif c.get('seller_type') == 'Private':
        scores[0] = 3; exps[0] = f"{seller} — bireysel satıcı. Markup yok ama garanti/iade riski; resmi kanal değil."
    else:
        scores[0] = 5; exps[0] = f"{seller} — bağımsız ikinci el bayisi (DubiCars'ta listeli). Web-doğrulaması yapılamadı (dealers.json'da kayıt yok)."
    # 1 Spec
    ex = c.get('status_export')
    if ex == 'only_for_export':
        scores[1] = 0; exps[1] = "⚠ SADECE İHRAÇ — UAE'de plakalanamaz."; vetoes.append('Export Only')
    elif ex == 'can_be_exported':
        scores[1] = 9; exps[1] = "GCC spec ✓. İlanda 'can be exported' ibaresi var (gri alan), o yüzden 9."
    else:
        scores[1] = 10; exps[1] = "GCC spec ✓, UAE pazarı için."
    # 2 KM
    km = c.get('km') or 0
    if c.get('state') == 'new' or km == 0:
        scores[2] = 10; exps[2] = "Sıfır araç (0 km)."
    else:
        apy = km // max(1, age)
        if age >= 6 and km < age*1500:
            scores[2] = 0; exps[2] = f"{km:,} km / {age} yıl = ~{apy:,} km/yıl → ANORMAL DÜŞÜK, odometre şüphesi."; vetoes.append('KM tampering')
        elif apy <= 20000:
            scores[2] = 10; exps[2] = f"{km:,} km, yılda ~{apy:,} km → normal (UAE 15-20K)."
        elif apy <= 25000:
            scores[2] = 8; exps[2] = f"yılda ~{apy:,} km → biraz yüksek."
        elif apy <= 35000:
            scores[2] = 5; exps[2] = f"yılda ~{apy:,} km → yüksek, sebebini sor (filo?)."
        else:
            scores[2] = 2; exps[2] = f"yılda ~{apy:,} km → çok yüksek, filo/Uber muhtemel."
    # 3 Warranty
    if c.get('is_warranty') or c.get('warranty'):
        scores[3] = 7; exps[3] = "Garanti VAR ✓ (süre/transfer/resmi-mi net değil — teyit et)."
    else:
        scores[3] = 2; exps[3] = "Garanti belirtilmemiş. Çin markasında özellikle önemli — sor."
    # 4 Resale
    s5 = rt(RESALE, c['make'], 5); scores[4] = s5
    exps[4] = f"{c['make']} — 3 yılda tahmini değer kaybı {DEP.get(s5,'~%50')}." + (" UAE altın standardı." if s5>=9 else "")
    # 5 Fiyat
    if med and c.get('price'):
        vr = c['price']/med; pct = round((1-vr)*100)
        if vr < 0.80:
            scores[5] = 2; exps[5] = f"Benzer medyan ~{int(med):,}; %{-pct} altı → ANORMAL UCUZ, neden? (risk)."
        elif vr <= 0.95:
            scores[5] = 10; exps[5] = f"Benzer medyan ~{int(med):,}; %{pct} altı → sweet spot, iyi alım."
        elif vr <= 1.05:
            scores[5] = 8; exps[5] = f"Benzer medyan civarı (~{int(med):,} AED)."
        elif vr <= 1.15:
            scores[5] = 6; exps[5] = f"Benzer medyan ~{int(med):,}; %{-pct} üstü."
        else:
            scores[5] = 4; exps[5] = f"Benzer medyan ~{int(med):,}; %{-pct} üstü → pahalı."
    else:
        scores[5] = 6; exps[5] = "Benzer ilan az (≥3 yok) → fiyat kıyası yapılamadı."
    # 6 Servis
    s9 = rt(SERVICE, c['make'], 6); scores[6] = s9
    lvl = 'çok iyi' if s9>=9 else 'iyi' if s9>=7 else 'orta' if s9>=5 else 'belirsiz'
    exps[6] = f"{c['make']} — UAE servis/parça erişimi {lvl} ({s9}/10)."
    # 7 Boyut
    bt = c.get('body_type'); seats = int(c.get('seats') or 5)
    if bt == 'SUV/Crossover':
        if seats >= 7:
            scores[7] = 4; exps[7] = "7 koltuklu büyük SUV — kompakt hedeften büyük."
        else:
            scores[7] = 10; exps[7] = "Kompakt SUV/crossover — kullanım tipine uygun."
    elif bt == 'Hatchback':
        scores[7] = 7; exps[7] = "Hatchback — biraz küçük ama kullanılabilir."
    else:
        scores[7] = 4; exps[7] = f"{bt} — SUV kullanım tipine tam uymuyor."
    # 8 Donanım
    feats = []
    if c.get('is_360'): feats.append('360 kamera')
    if c.get('drive_type') and re.search(r'all|four', c['drive_type'], re.I): feats.append('AWD/4WD')
    scores[8] = 7 if feats else 5
    exps[8] = (('Öne çıkan: ' + ', '.join(feats) + '. ') if feats else '') + "Granül donanım (ADAS vb.) veride sınırlı; düşük ağırlık."
    # 9 Geçmiş
    sh = c.get('service_history')
    if sh == 'Yes':
        scores[9] = 8; exps[9] = "Servis geçmişi VAR. VIN/kaza için RTA cert (AED 50) ile teyit."
    elif sh == 'No':
        scores[9] = 4; exps[9] = "Servis geçmişi 'Yok' denmiş. VIN + RTA Vehicle Status Certificate ile kontrol et."
    else:
        scores[9] = 5; exps[9] = "Geçmiş belirsiz; VIN iste + RTA cert (AED 50)."
    return scores, exps, vetoes


W = [18,12,10,10,15,10,8,7,5,5]


def total(scores, vetoes):
    t = sum(s*w for s, w in zip(scores, W))/10
    if 'Export Only' in vetoes: t = min(t, 20)
    if 'KM tampering' in vetoes: t = min(t, 30)
    return round(t)


def auto_advice(c, scores, t):
    bits = []
    mk = c['make']
    if scores[4] >= 9: bits.append(f"{mk} UAE'de resale kralı — 3 yıl sonra az zararla satarsın")
    elif scores[4] <= 4: bits.append(f"{mk} resale zayıf — 3 yıl sonra satması zor, değer kaybı yüksek")
    if scores[2] == 10 and c.get('state') != 'new': bits.append("düşük km")
    elif scores[2] <= 4: bits.append("yüksek km (filo/Uber riski, sebebini sor)")
    if scores[3] >= 7: bits.append("garanti var")
    else: bits.append("garanti belirtilmemiş")
    if scores[5] == 10: bits.append("fiyat benzerlerinin altında (iyi alım)")
    elif scores[5] <= 4: bits.append("fiyat yüksek/şüpheli")
    if scores[7] == 10: bits.append("boyut uygun (kompakt SUV)")
    head = {True:'Güçlü aday: ', False:''}[t >= 73]
    return head + '; '.join(bits) + ". Detayları kriter kriter aşağıda; satın almadan VIN + RTA + bağımsız inspection şart."


GEN_Q = [
    "VIN ver → RTA Vehicle Status Certificate (kaza/sahiplik/ceza geçmişi)",
    "Garanti alıcıya transfer oluyor mu, kalan süre/km?",
    "Servis geçmişi tam mı, yetkili serviste mi bakıldı?",
    "Önceki kullanım: şahsi mi, filo/kiralık mı?",
    "Üzerinde ödenmemiş kredi/lien var mı (bank clearance)?",
    "Bağımsız inspection (AAA/Carzaty) için izin var mı?",
]


def main():
    data = json.load(open(SRC, encoding='utf-8'))
    L = [c for c in data['listings'] if c.get('body_type') not in EXCLUDE_BODY and c.get('transmission') != 'Manual']
    g = defaultdict(list); gm = defaultdict(list)
    for c in L:
        if isinstance(c.get('price'), (int, float)) and c['price'] > 0:
            g[(c['make'], c['model'], c['year'])].append(c['price']); gm[(c['make'], c['model'])].append(c['price'])
    MED = {k: statistics.median(v) for k, v in g.items() if len(v) >= 3}
    MEDMM = {k: statistics.median(v) for k, v in gm.items() if len(v) >= 3}
    out = []
    for c in L:
        med = MED.get((c['make'], c['model'], c['year'])) or MEDMM.get((c['make'], c['model']))
        scores, exps, vetoes = score_car(c, med)
        t = total(scores, vetoes)
        rec = {
            'id': str(c.get('id')),
            'make': c.get('make'), 'model': c.get('model'), 'year': c.get('year'),
            'km': c.get('km') or 0, 'price': c.get('price') or 0,
            'fuel': FUEL_TR.get(c.get('fuel_type'), c.get('fuel_type') or '?'),
            'spec': c.get('specs') or 'GCC', 'state': c.get('state'),
            'body': c.get('body_type'),
            'seller': c.get('seller') or '?', 'sellerType': 'private' if c.get('seller_type') == 'Private' else 'dealer',
            'link': c.get('url') or '', 'image': c.get('image') or '',
            'scores': scores, 'explanations': exps,
            'advice': auto_advice(c, scores, t),
            'questions': GEN_Q,
            'vetoes': vetoes,
            'extras': {'sigorta': round((c.get('price') or 0)*0.04), 'tescil': 420, 'servisYil': 0},
        }
        cur = CURATED.get(rec['id'])
        if cur:
            rec.update(cur); rec['curated'] = True
        out.append(rec)
    out.sort(key=lambda r: -total(r['scores'], r.get('vetoes', [])))
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    from collections import Counter
    print(f"{len(out)} araç -> cars.json")
    print("verdict:", dict(Counter('Güçlü' if total(r['scores'],r.get('vetoes',[]))>=73 else 'Bakılabilir' if total(r['scores'],r.get('vetoes',[]))>=62 else 'Şüpheli' if total(r['scores'],r.get('vetoes',[]))>=50 else 'Geç' for r in out)))
    print("fotolu:", sum(1 for r in out if r['image']))


if __name__ == '__main__':
    main()
