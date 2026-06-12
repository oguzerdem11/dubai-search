#!/usr/bin/env python3
"""Dubizzle listings'i listings.json formatına çevir + entegre et.
Manuel curated liste — WebFetch ile çekildi 2026-05-28 sabah.

Foto çekme: curl ile sayfa HTML'i indir, __NEXT_DATA__ JSON içindeki
reduxWrapperActionsGIPP > listings/detailPropertyRequest/fulfilled > payload.photos
arrayinden 'main' URL'lerini al.
"""
import json
import re
import urllib.request
from pathlib import Path

SQFT_TO_M2 = 0.092903
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
CACHE_DIR = Path("/home/borsa/projects/dubai-search/homes/data/dubizzle_html")
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def fetch_listing_photos(url: str, listing_id: str) -> list:
    """Dubizzle ilanından foto URL'leri çek. Cache'ler."""
    cache_path = CACHE_DIR / f"{listing_id}.html"
    if cache_path.exists():
        html = cache_path.read_text()
    else:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", errors="ignore")
            cache_path.write_text(html)
        except Exception as e:
            print(f"  Fetch error {listing_id}: {e}")
            return []

    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
        acts = data.get("props", {}).get("pageProps", {}).get("reduxWrapperActionsGIPP", [])
        for a in acts:
            if isinstance(a, dict) and a.get("type") == "listings/detailPropertyRequest/fulfilled":
                photos = (a.get("payload") or {}).get("photos") or []
                return [p.get("main") for p in photos if isinstance(p, dict) and p.get("main")]
    except Exception as e:
        print(f"  Parse error {listing_id}: {e}")
    return []

# Dubizzle'dan WebFetch ile çekilmiş ilanlar (Marina + JBR)
# Sadece eleyici geçenler: ≥70m², ≥2 banyo, ≤90k, 1-2BR
DUBIZZLE_LISTINGS = [
    # Marina 1BR — eleyici geçenler
    {
        "listing_id": "dz-2-297252",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/4/28/spacious-layout-community-view-prime-lo-2-297252/",
        "building_name": "Ocean Heights",
        "community": "Dubai Marina",
        "price_aed_yearly": 88999,
        "size_sqft": 884,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "unknown",
        "source": "dubizzle",
        "coordinates": None,  # PF'den eşleştirilecek
    },
    {
        "listing_id": "dz-2-146518",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/23/highest-floor-unit-flexible-terms-stunn-2-146518/",
        "building_name": "Ocean Heights",
        "community": "Dubai Marina",
        "price_aed_yearly": 87000,
        "size_sqft": 929,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "unknown",
        "source": "dubizzle",
        "coordinates": None,
    },
    {
        "listing_id": "dz-2-158061",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/23/panoramic-marina-and-sea-views-good-cat-2-158061/",
        "building_name": "Ocean Heights",
        "community": "Dubai Marina",
        "price_aed_yearly": 78000,
        "size_sqft": 1005,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "unknown",
        "source": "dubizzle",
        "coordinates": None,
    },
    {
        "listing_id": "dz-2-913871",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/21/fully-furnished-1-bedroom-with-full-mar-2-913871/",
        "building_name": "Al Sahab Tower 2",
        "community": "Dubai Marina",
        "price_aed_yearly": 90000,
        "size_sqft": 944,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "furnished",
        "source": "dubizzle",
        "coordinates": None,
    },
    {
        "listing_id": "dz-2-134838",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/3/5/fully-furnished-one-bedroom-i-bright-an-2-134838/",
        "building_name": "DAMAC Heights",
        "community": "Dubai Marina",
        "price_aed_yearly": 90000,
        "size_sqft": 831,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "furnished",
        "source": "dubizzle",
        "coordinates": None,
    },
    {
        "listing_id": "dz-2-311206",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/19/fully-furnished-modern-vacant-now-2-311206/",
        "building_name": "MAG 218",
        "community": "Dubai Marina",
        "price_aed_yearly": 82500,
        "size_sqft": 898,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "furnished",
        "source": "dubizzle",
        "coordinates": None,
    },
    # JBR — Bahar 6 (2 ek ilan)
    {
        "listing_id": "dz-2-326031",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/19/fully-furnished-sea-view-spacious-layou-2-326031/",
        "building_name": "Bahar 6",
        "community": "Jumeirah Beach Residence",
        "price_aed_yearly": 85000,
        "size_sqft": 761,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "furnished",
        "source": "dubizzle",
        "coordinates": None,
    },
    {
        "listing_id": "dz-2-275541",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/19/exclusive-vacant-ain-dubai-view-2-275541/",
        "building_name": "Bahar 6",
        "community": "Jumeirah Beach Residence",
        "price_aed_yearly": 90000,
        "size_sqft": 779,
        "bedrooms": 1,
        "bathrooms": 2,
        "furnishing": "unknown",
        "source": "dubizzle",
        "coordinates": None,
    },
    # JBR — Rimal 4 (yeni bina, koord doğrulanamadı — kart "mesafe yok" gösterecek)
    {
        "listing_id": "dz-2-996167",
        "listing_url": "https://dubai.dubizzle.com/property-for-rent/residential/apartmentflat/2026/5/20/seaatlantisdubai-ain-view-high-floor-va-2-996167/",
        "building_name": "Rimal 4",
        "community": "Jumeirah Beach Residence",
        "price_aed_yearly": 90000,
        "size_sqft": 1296,
        "bedrooms": 2,
        "bathrooms": 3,
        "furnishing": "unknown",
        "source": "dubizzle",
        "coordinates": None,
    },
]


def listings_to_pf_format(dz_listings, pf_listings):
    """Dubizzle ilanlarını PF listings.json formatına çevir.
    Aynı binada PF ilanı varsa koordinatı kopyala.
    PF'de yoksa research file'dan koord almayı dener."""
    # Bina → koordinat eşlemesi (PF'den)
    bn_coords = {}
    for L in pf_listings:
        bn = L.get("building_name", "")
        coords = L.get("coordinates")
        if bn and coords and bn not in bn_coords:
            bn_coords[bn] = coords

    # Research dosyalarından koord eşlemesi (PF'de olmayan binalar için)
    import re, glob
    for fn in glob.glob("/home/borsa/projects/dubai-search/homes/data/research/*.json"):
        try:
            r = json.load(open(fn))
        except Exception:
            continue
        bn = r.get("building_name", "")
        c = r.get("coordinates")
        if bn and c and c.get("lat") and bn not in bn_coords:
            bn_coords[bn] = {"lat": c["lat"], "lng": c["lng"]}

    # Bina name normalize (Dubizzle'da farklı yazımlar olabilir)
    name_map = {
        "Marina Opal Tower": "Opal Tower Marina",
        "Mag 218 Tower": "MAG 218",
        "DEC Towers": "DEC Tower 1",
        "Marina Diamonds": "Marina Diamond 6",
        "Studio One Tower": "Studio One",
        "Dream Tower 1": "Dream Tower 1",
        "Time Place": "Time Place Tower",
        "Al Sahab Tower 2": "Al Sahab 2",   # PF'de "Al Sahab 2" olarak yazılı (coord eşleşmesi için)
        "DAMAC Heights": "Damac Heights",    # case farkı
    }
    # PF'de eşleşmesi gereken ama isim aynı olmasını istediğimiz binalar için:
    # name_map çağrıldıktan sonra coords almak için kullanılır.
    # Görünür isim için ayrı bir display_map (kart başlığında "DAMAC Heights" gösterilsin)
    display_name_map = {
        "Al Sahab 2": "Al Sahab Tower 2",   # PF'de Al Sahab 2 ama biz "Al Sahab Tower 2" gösterelim
        "Damac Heights": "DAMAC Heights",   # tutarlı yazım
    }

    out = []
    for d in dz_listings:
        bn_orig = d["building_name"]
        bn_lookup = name_map.get(bn_orig, bn_orig)  # PF coord aramak için (Al Sahab 2 vb)
        coords = bn_coords.get(bn_lookup) or d.get("coordinates")
        # Display ismi: ya display_name_map'ten ya orijinal
        bn = display_name_map.get(bn_lookup, bn_orig)
        size_m2 = round(d["size_sqft"] * SQFT_TO_M2, 2)

        # Foto çek
        print(f"  Foto çekiliyor: {d['listing_id']}...")
        photos = fetch_listing_photos(d["listing_url"], d["listing_id"])
        print(f"    → {len(photos)} foto")

        # must_have_check (eleyici)
        passes_size = size_m2 >= 70
        passes_bath = d["bathrooms"] >= 2
        passes_pets = True  # Dubizzle filter ile zaten pet-allowed
        passes_price = d["price_aed_yearly"] <= 90000
        passes_br = d["bedrooms"] in (1, 2)

        out.append({
            "listing_id": d["listing_id"],
            "listing_url": d["listing_url"],
            "scraped_at": "2026-05-28T03:30:00Z",
            "building_name": bn,
            "community": d["community"],
            "sub_area": d["community"],
            "address_full": f"{bn}, {d['community']}, Dubai",
            "coordinates": coords,
            "price_aed_yearly": d["price_aed_yearly"],
            "price_aed_monthly": round(d["price_aed_yearly"] / 12, 2),
            "price_unknown": False,
            "size_sqft": d["size_sqft"],
            "size_m2": size_m2,
            "size_unknown": False,
            "bedrooms": d["bedrooms"],
            "bathrooms": float(d["bathrooms"]),
            "furnishing": d["furnishing"],
            "available_from": None,
            "description_full": "",  # Dubizzle detay sayfası ayrı fetch gerek
            "amenities": {
                "chiller_free": False, "pool": True, "gym": True, "central_ac": True,
                "covered_parking": True, "balcony": True, "built_in_wardrobes": False,
                "concierge": True, "security_24_7": True, "kitchen_appliances": True,
                "pets_allowed": True, "shared_pool": True, "shared_spa": False,
                "private_pool": False, "private_garden": False, "private_jacuzzi": False,
                "private_gym": False, "childrens_pool": False, "childrens_play_area": False,
                "barbecue_area": False, "lobby_in_building": True, "walk_in_closet": False,
                "view_of_water": False, "view_of_landmark": False, "study": False,
                "maid_room": False, "maid_service": False, "vastu_compliant": False,
            },
            "must_have_check": {
                "size_min_70m2": passes_size,
                "min_2_bathrooms": passes_bath,
                "pets_allowed": passes_pets,
                "max_90k_aed": passes_price,
                "br_1_or_2": passes_br,
                "all_passed": all([passes_size, passes_bath, passes_pets, passes_price, passes_br]),
            },
            "payment_cheques": None,
            "payment_negotiable": False,
            "regulatory": {"reference": None, "listed_days_ago": None, "broker_license": None, "agency_license": None, "zone_name": bn, "dld_permit": None},
            "agent": {"name": "(Dubizzle)", "agency": "(Dubizzle)", "phone": None, "whatsapp": None},
            "images": photos,
            "market_data": {},
            "source": "dubizzle",
        })
    return out


def main():
    parsed_path = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")
    with open(parsed_path) as f:
        data = json.load(f)
    listings = data.get("listings", data) if isinstance(data, dict) else data

    # Dubizzle ID'leriyle çakışma var mı kontrol et (re-run idempotent olsun)
    existing_ids = {L.get("listing_id") for L in listings}
    new_dz_listings = [d for d in DUBIZZLE_LISTINGS if d["listing_id"] not in existing_ids]
    print(f"Dubizzle yeni ilan: {len(new_dz_listings)} (toplam {len(DUBIZZLE_LISTINGS)})")

    pf_format = listings_to_pf_format(new_dz_listings, listings)
    print(f"PF formatına çevrildi: {len(pf_format)}")

    # Ekle
    listings.extend(pf_format)
    print(f"Yeni toplam ilan: {len(listings)}")

    # Kaydet
    if isinstance(data, dict):
        data["listings"] = listings
    else:
        data = listings
    with open(parsed_path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print("✓ listings.json güncellendi")


if __name__ == "__main__":
    main()
