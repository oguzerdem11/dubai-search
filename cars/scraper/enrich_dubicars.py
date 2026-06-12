#!/usr/bin/env python3
"""Her ilanın dubicars detay sayfasını çekip zengin alanları listings.json'a ekler.
46-alan gömülü JSON (is_inspected, is_warranty, status_export, drive_type, cylinders,
price_local/export/discounted, location...) + 'Service history: Yes/No' + aktif rozetler
(Verified Seller / Certified Pre-Owned). Idempotent: 'enriched' flag'i olan atlanır."""
import urllib.request, re, json, html as H, time, sys, os

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36'
PATH = '/home/borsa/projects/dubai-search/cars/data/listings.json'

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en'})
    return urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')


def parse_detail(raw):
    t = H.unescape(raw)
    out = {}
    # 46-alan gömülü JSON
    m = re.search(r'\{[^{}]*"car_full_name"[^{}]*\}', t)
    if m:
        try:
            d = json.loads(m.group(0))
            for k in ['mileage', 'drive_type', 'cylinders', 'color_interior', 'color_exterior',
                      'is_warranty', 'is_inspected', 'is_360', 'is_video', 'is_financed',
                      'image_count', 'location', 'price_local', 'price_export', 'price_discounted',
                      'status_export', 'seller_id']:
                if k in d:
                    out[k] = d[k]
        except Exception:
            pass
    # service history (key-value)
    sh = re.search(r'Service history\s*</span>\s*<span>\s*([^<]+?)\s*</span>', t, re.I)
    if sh:
        out['service_history'] = sh.group(1).strip()
    return out


def main():
    data = json.load(open(PATH, encoding='utf-8'))
    L = data['listings']
    todo = [c for c in L if c.get('url') and not c.get('enriched')]
    print(f"{len(todo)}/{len(L)} ilan zenginleştirilecek")
    done = 0
    for c in todo:
        try:
            det = parse_detail(fetch(c['url']))
        except Exception as e:
            print(f"  {c.get('id')} HATA: {e}", file=sys.stderr)
            continue
        c.update(det)
        # exact mileage varsa km'yi güncelle
        if isinstance(det.get('mileage'), (int, float)) and det['mileage'] >= 0:
            c['km'] = det['mileage']
        c['enriched'] = True
        done += 1
        if done % 50 == 0:
            json.dump(data, open(PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            print(f"  {done}/{len(todo)} (ara kayıt)")
        time.sleep(0.4)
    json.dump(data, open(PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # özet
    from collections import Counter
    print(f"\nBitti: {done} zenginleştirildi")
    print("is_inspected:", Counter(c.get('is_inspected') for c in L))
    print("status_export:", Counter(c.get('status_export') for c in L))
    print("service_history:", Counter(c.get('service_history') for c in L))
    print("is_warranty:", Counter(c.get('is_warranty') for c in L))
    print("drive_type:", Counter(c.get('drive_type') for c in L))


if __name__ == '__main__':
    main()
