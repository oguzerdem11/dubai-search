#!/usr/bin/env python3
"""Bayut/Dubizzle lokal scrape JSON'larını PF formatına normalize edip listings.json'a merge eder.

Kullanım:
  python3 scraper/import_external.py            # iki kaynağı da işle
  python3 scraper/import_external.py --bayut    # sadece Bayut
  python3 scraper/import_external.py --dubizzle # sadece Dubizzle

Mantık:
- data/bayut_listings.json veya data/dubizzle_listings.json okur
- description_full + amenities_raw + PF amenity parse mantığı uygulanır
- Sayısal eleyici (>=70m², >=2 banyo, <=160k AED, 1-2BR) uygulanır
- PF formatlı dict üretir (parse.py çıktısıyla aynı şema)
- listings.json'a ekler (lid prefix `by-` veya `dz-` ile çakışma yok, idempotent)
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/borsa/projects/dubai-search/homes")
sys.path.insert(0, str(ROOT / "scraper"))

# parse.py'deki PF amenity mantığını reuse et
from parse import (  # type: ignore
    parse_amenities,
    detect_payment_cheques,
    MIN_SIZE_M2,
    MIN_BATHROOMS,
    MAX_PRICE_AED,
    ALLOWED_BR,
)

BAYUT_FILE = ROOT / "data" / "bayut_listings.json"
DUBIZZLE_FILE = ROOT / "data" / "dubizzle_listings.json"
LISTINGS_FILE = ROOT / "data" / "parsed" / "listings.json"


def _flatten_i18n(val):
    """Dict ise {ar, en} formatından en'i çıkar. String ise olduğu gibi döner."""
    if isinstance(val, dict):
        return val.get("en") or val.get("EN") or val.get("name") or next(iter(val.values()), "")
    if isinstance(val, list) and val:
        return _flatten_i18n(val[0])
    return val or ""


# Bayut/Dubizzle listing URL slug → ana community map
# Bayut: bayut.com/to-rent/apartments/dubai/<slug>/...
# Dubizzle: dubai.dubizzle.com/property-for-rent/residential/apartments/<slug>/...
URL_SLUG_TO_COMMUNITY = {
    "dubai-marina": "Dubai Marina",
    "marina": "Dubai Marina",
    "jumeirah-beach-residence-jbr": "Jumeirah Beach Residence",
    "jumeirah-beach-residence": "Jumeirah Beach Residence",
    "jbr": "Jumeirah Beach Residence",
    "bluewaters": "Bluewaters Island",
    "bluewaters-island": "Bluewaters Island",
    "jumeirah-lake-towers-jlt": "Jumeirah Lake Towers",
    "jumeirah-lake-towers": "Jumeirah Lake Towers",
    "jlt": "Jumeirah Lake Towers",
    "business-bay": "Business Bay",
    "downtown-dubai": "Downtown Dubai",
    "downtown": "Downtown Dubai",
    "city-walk": "City Walk",
    "palm-jumeirah": "Palm Jumeirah",
}


def _community_from_url(url: str) -> str | None:
    """Listing URL'inden ana bölgeyi çıkar (bina ismi değil)."""
    if not url:
        return None
    u = url.lower()
    for slug, name in URL_SLUG_TO_COMMUNITY.items():
        if f"/{slug}/" in u or f"/{slug}-" in u:
            return name
    return None


def _build_building_to_community_map() -> dict:
    """PF listings'ten bina_ismi(lower) → community map çıkar.
    Bayut/Dubizzle bina ismi geldiğinde, aynı bina PF'de varsa community'sini ödünç al."""
    m = {}
    try:
        data = json.loads(LISTINGS_FILE.read_text())
        listings = data.get("listings") if isinstance(data, dict) else data
        for l in listings:
            if l.get("source") and l.get("source") != "propertyfinder":
                continue
            bn = (l.get("building_name") or "").strip().lower()
            c = (l.get("community") or "").strip()
            if bn and c and bn not in m:
                m[bn] = c
    except Exception:
        pass
    return m


# Lazy-load — main()'de set edilir
BUILDING_TO_COMMUNITY: dict = {}


def normalize_one(raw: dict, source: str) -> dict | None:
    """Bayut/Dubizzle ham → PF formatlı listing dict."""
    lid = raw.get("listing_id")
    if not lid:
        return None

    yearly = round(raw.get("price_aed_yearly") or 0)
    monthly = round((raw.get("price_aed_monthly") or 0), 2)
    m2_raw = raw.get("size_m2") or 0
    m2 = round(m2_raw, 2) if m2_raw else 0
    sqft_raw = raw.get("size_sqft") or 0
    sqft = round(sqft_raw) if sqft_raw else 0
    br = raw.get("bedrooms") or 0
    ba = raw.get("bathrooms") or 0

    # Eleyici: bot scrape'lerde URL parametresi sızdırılmış olabilir, yine de kontrol et
    must = {
        "size_min_70m2": m2 >= MIN_SIZE_M2 if m2 else False,
        "min_2_bathrooms": ba >= MIN_BATHROOMS,
        "max_160k_aed": yearly <= MAX_PRICE_AED if yearly else False,
        "br_1_or_2": br in ALLOWED_BR,
    }
    must["all_passed"] = all(must.values())

    # i18n normalize (Dubizzle dict döner: {"ar": "...", "en": "..."})
    bn = _flatten_i18n(raw.get("building_name"))
    comm_raw = _flatten_i18n(raw.get("community"))
    desc = _flatten_i18n(raw.get("description_full"))
    desc_for_parse = desc if isinstance(desc, str) else (str(desc) if desc else "")

    # Community fix — 3 katmanlı fallback:
    # 1. Listing URL slug (dubai-marina, jbr, vs.)
    # 2. PF listings'ten öğrenilen bina→community map
    # 3. Raw community (genelde bina ismi geliyor Bayut/Dubizzle'da)
    comm_from_url = _community_from_url(raw.get("listing_url") or "")
    bina_str = str(bn).strip() if bn else ""
    comm_raw_str = str(comm_raw).strip() if comm_raw else ""

    # Bina→community lookup (PF listings'ten önceden öğrenilen map)
    comm_from_bina = None
    if BUILDING_TO_COMMUNITY:
        # Önce building_name, sonra raw_community (bayut bina ismini community alanına koymuş)
        for candidate in (bina_str, comm_raw_str):
            if candidate:
                key = candidate.lower()
                if key in BUILDING_TO_COMMUNITY:
                    comm_from_bina = BUILDING_TO_COMMUNITY[key]
                    break

    if comm_from_url:
        # URL kesin: bölge URL slug'ında. Eğer raw community bir bina ismi gibi
        # görünüyor (Marina/JBR vs. olmayan), URL'i tercih et.
        comm = comm_from_url
        # Eğer raw community gerçek bölge ismiyle eşleşiyorsa onu kullan (Bayut JLT-Cluster gibi alt-bölge bilgisi)
        if isinstance(comm_raw, str) and any(k in comm_raw.lower() for k in [
            "marina", "jbr", "jumeirah", "bluewaters", "business bay", "downtown", "palm", "city walk"
        ]):
            comm = comm_raw
        # Building_name boşsa, raw community'yi bina adı olarak kabul et
        if not (bn and str(bn).strip()) and isinstance(comm_raw, str) and comm_raw.strip() and comm_raw != comm_from_url:
            bn = comm_raw
    elif comm_from_bina:
        # URL yok ama bina ismi bilinen bir bina (PF map'inde) → community çıkar
        comm = comm_from_bina
        # Eğer bn boş ve raw community bina ismiyse, onu bn'a koy
        if not bina_str and comm_raw_str:
            bn = comm_raw_str
    else:
        comm = comm_raw or "Dubai"
        # Hala bilinmeyen bölge — building_name'i raw community ile dene
        if not bina_str and comm_raw_str:
            bn = comm_raw_str

    # Amenities — PF parser reuse + raw flags
    raw_amenities = raw.get("amenities_raw") or []
    am_list = []
    for a in raw_amenities:
        if isinstance(a, dict):
            txt = _flatten_i18n(a.get("text") or a.get("name") or "")
            am_list.append({"code": (a.get("key") or ""), "name": str(txt)})
    amenities = parse_amenities(am_list, desc_for_parse)

    # Payment cheques — description'dan
    cheques, negotiable = detect_payment_cheques(desc_for_parse)

    coords = raw.get("coordinates") or {}

    return {
        "listing_id": lid,
        "listing_url": raw.get("listing_url") or "",
        "source": source,  # "bayut" | "dubizzle"
        "scraped_at": raw.get("scraped_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "building_name": (bn if isinstance(bn, str) else str(bn)).strip(),
        "community": (comm if isinstance(comm, str) else str(comm)).strip(),
        "sub_area": "",
        "address_full": "",
        "coordinates": {"lat": coords.get("lat"), "lng": coords.get("lng")},
        "price_aed_yearly": yearly,
        "price_aed_monthly": monthly,
        "price_period": raw.get("price_period") or "yearly",
        "price_unknown": not (yearly and yearly > 0),
        "size_sqft": sqft,
        "size_m2": m2,
        "size_unknown": not (m2 and m2 > 0),
        "bedrooms": br,
        "bathrooms": ba,
        "furnishing": raw.get("furnishing") or "unknown",
        "payment_cheques": cheques,
        "payment_negotiable": negotiable,
        "available_from": raw.get("available_from"),
        "amenities": amenities,
        "agent": {
            "name": (raw.get("agent_raw") or {}).get("name"),
            "agency": (raw.get("agent_raw") or {}).get("agency"),
            "phone": (raw.get("agent_raw") or {}).get("phone"),
            "whatsapp": None,
            "languages": None,
            "is_super_agent": False,
        },
        "description_full": (desc_for_parse or "")[:5000],
        "images": (raw.get("images") or [])[:25],
        "regulatory": {
            "reference": raw.get("rera_number"),
            "listed_days_ago": None,
            "broker_license": None,
            "agency_license": None,
            "zone_name": raw.get("community"),
            "dld_permit": raw.get("permit_number"),
        },
        "market_data": {
            "price_vs_average_pct": None,
            "size_vs_average_pct": None,
            "area_average_rent": None,
            "area_average_size_sqft": None,
        },
        "must_have_check": must,
        "verified": raw.get("verified", False),
    }


def merge(source: str, file: Path):
    if not file.exists():
        print(f"  ⚠ {file.name} yok — atlandı")
        return 0

    raw_data = json.loads(file.read_text())
    raw_list = raw_data.get("listings", raw_data) if isinstance(raw_data, dict) else raw_data
    print(f"  {source}: {len(raw_list)} ham ilan okundu")

    # Listings.json oku
    parsed = json.loads(LISTINGS_FILE.read_text())
    existing = parsed.get("listings") if isinstance(parsed, dict) else parsed
    existing_lids = {l["listing_id"] for l in existing}

    added, updated, skipped = 0, 0, 0
    for raw in raw_list:
        norm = normalize_one(raw, source)
        if not norm:
            skipped += 1
            continue
        if norm["listing_id"] in existing_lids:
            # Update — yeni veriyle eskisini değiştir (scrape tarihini koru)
            for i, l in enumerate(existing):
                if l["listing_id"] == norm["listing_id"]:
                    existing[i] = norm
                    updated += 1
                    break
        else:
            existing.append(norm)
            added += 1

    parsed["listings"] = existing
    parsed["last_external_merge"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    LISTINGS_FILE.write_text(json.dumps(parsed, indent=2, ensure_ascii=False))
    print(f"  {source}: +{added} yeni, ~{updated} güncellendi, {skipped} atlandı (must_have_check fail)")
    return added + updated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bayut", action="store_true")
    ap.add_argument("--dubizzle", action="store_true")
    args = ap.parse_args()

    if not args.bayut and not args.dubizzle:
        # Default: hepsi
        args.bayut = True
        args.dubizzle = True

    # Bina→community map'i PF listings'ten önceden çıkar
    global BUILDING_TO_COMMUNITY
    BUILDING_TO_COMMUNITY = _build_building_to_community_map()
    print(f"  Bina→community map: {len(BUILDING_TO_COMMUNITY)} bina ödünç verilebilir")

    total = 0
    if args.bayut:
        print("Bayut işleniyor...")
        total += merge("bayut", BAYUT_FILE)
    if args.dubizzle:
        print("Dubizzle işleniyor...")
        total += merge("dubizzle", DUBIZZLE_FILE)
    print(f"\n✓ Toplam {total} ilan entegre edildi → {LISTINGS_FILE}")


if __name__ == "__main__":
    main()
