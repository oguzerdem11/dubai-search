#!/usr/bin/env python3
"""dubicars.com scraper — SUV + electric, used+new, <=90k AED.
Veri kart JSON'undan (her ilanda gömülü) + data-item-kilometers + ld+json url.
GCC/Dubai filtresi UYGULANMAZ burada — panelde filtrelenir (eksik-spec ilanı eleme yok)."""
import urllib.request, re, json, html as H, time, sys, os

BASE = 'https://www.dubicars.com'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'
OUT_DIR = '/home/borsa/projects/dubai-search/cars/data'
MAX_PAGES = 220  # o=pa fiyat-artan; >90k görünce erken durur
PRICE_MAX = 90000
KM_MAX = 30000   # sadece used için
EXCLUDE_BODY = {'Pick Up Truck', 'Truck', 'Bus', 'Bike'}  # yolcu arabası değil

# Kapsam: GCC + Dubai + price<=90k (+ used km<=30k). dubicars URL fiyat/km filtreleri GÜVENİLMEZ
# (price_to yok sayılıyor) -> KODDA hard filtrele. o=pa = fiyat artan; min fiyat 90k'yı geçince dur.
TARGETS = [
    ('used', '/dubai/used', 'o=pa'),
    ('new',  '/dubai/new',  'o=pa'),
]


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en'})
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')


def parse_cards(raw):
    """Her ilanın gömülü JSON objesini (item_id + body_type içeren) çıkar."""
    txt = H.unescape(raw)
    records = {}
    for m in re.finditer(r'"item_id"\s*:\s*(\d+)', txt):
        start = txt.rfind('{', 0, m.start())
        if start < 0:
            continue
        depth, end = 0, None
        for j in range(start, min(len(txt), start + 6000)):
            c = txt[j]
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        if not end:
            continue
        try:
            d = json.loads(txt[start:end])
        except Exception:
            continue
        if 'body_type' in d and 'car_make' in d:
            records[d['item_id']] = d
    # km eşle (data-item-id ... data-item-kilometers)
    for iid, km in re.findall(r'data-item-id="(\d+)"[^>]*?data-item-kilometers="([^"]*)"', txt):
        iid = int(iid)
        if iid in records:
            records[iid]['km_text'] = km.strip()
    # detay url eşle
    for url, iid in re.findall(r'href="(https://www\.dubicars\.com/[a-z0-9-]+-(\d+)\.html)"', txt):
        iid = int(iid)
        if iid in records and 'url' not in records[iid]:
            records[iid]['url'] = url
    return records


def norm(d, segment):
    km = d.get('km_text', '')
    km_num = int(re.sub(r'[^\d]', '', km)) if re.search(r'\d', km) else None
    return {
        'id': d.get('item_id'),
        'url': d.get('url'),
        'title': f"{d.get('car_make','')} {d.get('car_model','')} {d.get('car_year','')}".strip(),
        'make': d.get('car_make'),
        'model': d.get('car_model'),
        'year': d.get('car_year'),
        'price': d.get('price'),
        'currency': d.get('currency', 'AED'),
        'km': km_num,
        'km_text': km,
        'body_type': d.get('body_type'),
        'fuel_type': d.get('fuel_type'),
        'transmission': d.get('transmission'),
        'condition': d.get('condition'),
        'state': d.get('state_of_vehicle'),
        'specs': d.get('regional_specs'),
        'city': d.get('city'),
        'color': d.get('exterior_color'),
        'seats': d.get('seat_count'),
        'doors': d.get('door_count'),
        'seller': d.get('seller_name'),
        'seller_type': d.get('seller_type'),
        'warranty': d.get('warranty'),
        'steering': d.get('steering_side'),
        'image': d.get('image_url'),
        'export_status': d.get('export_status'),
        'segment': segment,
    }


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    all_recs = {}
    dropped = {'state': 0, 'spec': 0, 'city': 0, 'price': 0, 'km': 0, 'body': 0, 'manual': 0}
    stats = {}
    capped = []
    for label, path, qs in TARGETS:
        kept_before = len(all_recs)
        seen = set()   # bu hedef için görülen id'ler (sayfa tekrarı tespiti)
        page = 1
        while page <= MAX_PAGES:
            url = f"{BASE}{path}?{qs}&page={page}"
            try:
                raw = fetch(url)
            except Exception as e:
                print(f"  [{label}] p{page} HATA: {e}", file=sys.stderr)
                break
            recs = parse_cards(raw)
            if not recs:
                break  # kart yok = liste sonu
            page_new_ids = [iid for iid in recs if iid not in seen]
            if not page_new_ids:
                break  # hep tekrar = liste sonu
            # fiyat artan sıralı: bu sayfadaki tüm (>0) fiyatlar 90k'yı geçtiyse bittik
            pp = [recs[i].get('price') for i in recs
                  if isinstance(recs[i].get('price'), (int, float)) and recs[i].get('price') > 0]
            if pp and min(pp) > PRICE_MAX:
                print(f"  [{label}] p{page}: min fiyat {min(pp)} > {PRICE_MAX} — durdu")
                break
            kept = 0
            for iid in page_new_ids:
                seen.add(iid)
                d = recs[iid]
                if d.get('state_of_vehicle') != label:
                    dropped['state'] += 1
                    continue
                pr = d.get('price')
                if not isinstance(pr, (int, float)) or pr <= 0 or pr > PRICE_MAX:
                    dropped['price'] += 1
                    continue
                if d.get('regional_specs') != 'GCC':
                    dropped['spec'] += 1
                    continue
                if d.get('city') != 'Dubai':
                    dropped['city'] += 1
                    continue
                if d.get('body_type') in EXCLUDE_BODY:
                    dropped['body'] += 1
                    continue
                if d.get('transmission') == 'Manual':
                    dropped['manual'] += 1
                    continue
                if label == 'used':
                    kmt = d.get('km_text', '')
                    kmn = int(re.sub(r'[^\d]', '', kmt)) if re.search(r'\d', kmt) else None
                    if kmn is not None and kmn > KM_MAX:
                        dropped['km'] += 1
                        continue
                all_recs[iid] = norm(d, label)
                kept += 1
            print(f"  [{label}] p{page}: {len(recs)} kart, {len(page_new_ids)} yeni id, {kept} GCC+Dubai tutuldu (toplam {len(all_recs)})")
            page += 1
            time.sleep(0.8)
        if page > MAX_PAGES:
            capped.append(label)
        stats[label] = len(all_recs) - kept_before

    out = list(all_recs.values())
    if capped:
        print(f"⚠️ SAYFA TAVANINA ULAŞILDI ({MAX_PAGES}): {capped} — daha fazla ilan olabilir, tavanı yükselt.")
    print(f"Elendi: state {dropped['state']}, fiyat>90k {dropped['price']}, GCC değil {dropped['spec']}, Dubai değil {dropped['city']}, km>30k {dropped['km']}")
    with open(f"{OUT_DIR}/listings.json", 'w', encoding='utf-8') as f:
        json.dump({'count': len(out), 'listings': out}, f, ensure_ascii=False, indent=1)
    print(f"\nTOPLAM: {len(out)} benzersiz ilan -> {OUT_DIR}/listings.json")
    print("Segment dağılımı:", stats)
    # hızlı özet
    from collections import Counter
    print("Spec:", dict(Counter(r['specs'] for r in out)))
    print("Şehir (top):", dict(Counter(r['city'] for r in out).most_common(6)))
    print("Kasa:", dict(Counter(r['body_type'] for r in out)))
    print("Yakıt:", dict(Counter(r['fuel_type'] for r in out)))


if __name__ == '__main__':
    main()
