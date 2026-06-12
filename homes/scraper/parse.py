#!/usr/bin/env python3
"""PropertyFinder __NEXT_DATA__ parser. Pilot v0."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

RAW_DIR = Path("/home/borsa/projects/dubai-search/homes/data/raw")
PARSED_DIR = Path("/home/borsa/projects/dubai-search/homes/data/parsed")
PARSED_DIR.mkdir(parents=True, exist_ok=True)

MIN_SIZE_M2 = 70
MIN_BATHROOMS = 2
MAX_PRICE_AED = 160000  # 2026-06-09: 90k → 160k. Panelde fiyat filtresiyle daraltılabilir.
ALLOWED_BR = {1, 2}
SQFT_TO_M2 = 0.092903

# PropertyFinder amenity codes — DOĞRULANMIŞ (153 ilanlık scan, 2026-05-28)
AMENITY_CODE_MAP = {
    "BA": "balcony",
    "BW": "built_in_wardrobes",
    "AC": "central_ac",          # (eskiden "CA" yanlıştı)
    "CS": "concierge",            # (eskiden "CO" yanlıştı — CO = Children's Pool!)
    "CP": "covered_parking",
    "SY": "gym",                  # PF: Shared Gym (eskiden "GY" yoktu PF'de)
    "PY": "private_gym",
    "BK": "kitchen_appliances",   # (eskiden "KA" yanlıştı)
    "MR": "maid_room",
    "MS": "maid_service",
    "PA": "pets_allowed",
    "PP": "private_pool",
    "PG": "private_garden",
    "PJ": "private_jacuzzi",
    "SE": "security_24_7",
    "SP": "shared_pool",
    "SS": "shared_spa",
    "CO": "childrens_pool",       # PF: Children's Pool
    "PR": "childrens_play_area",
    "BR": "barbecue_area",
    "LB": "lobby_in_building",
    "WC": "walk_in_closet",
    "VW": "view_of_water",
    "BL": "view_of_landmark",
    "VC": "vastu_compliant",
    "ST": "study",
    "CF": "chiller_free",         # Bazı ilanlarda code olarak da gelir
    "PO": "pool",                  # Eski/jenerik kod (varsa)
}

# Açıklamada (description) bulunursa amenity'i TRUE yapan keyword'ler
AMENITY_KEYWORDS = {
    "gym": ["fully equipped gym", "well-equipped gym", "modern gym", "fitness center", "fitness centre", "shared gym", "private gym", "spor salonu"],
    "pool": ["swimming pool", "infinity pool", "rooftop pool", "havuz"],
    "shared_pool": ["shared pool"],
    "private_pool": ["private pool"],
    "concierge": ["concierge", "konsiyerj", "front desk", "reception desk"],
    "covered_parking": ["covered parking", "basement parking", "underground parking", "kapalı otopark", "reserved parking"],
    "security_24_7": ["24 hour security", "24/7 security", "round-the-clock security", "cctv", "güvenlik", "24-hour security"],
    "balcony": ["balcony", "balkon"],
    "kitchen_appliances": ["kitchen appliances", "fully fitted kitchen", "fitted kitchen", "white goods"],
    "built_in_wardrobes": ["built-in wardrobes", "built in wardrobes", "fitted wardrobes"],
    "central_ac": ["central a/c", "central ac", "central air conditioning", "centralized cooling"],
}


def extract_next_data(html: str) -> dict:
    m = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.+?)</script>',
        html,
        re.DOTALL,
    )
    if not m:
        raise ValueError("__NEXT_DATA__ not found")
    return json.loads(m.group(1))


def parse_amenities(amenities_list, description_text: str) -> dict:
    """Map PropertyFinder amenities. amenities_list is a list of {code,name} dicts.
    Description'da geçen amenity keyword'leri de TRUE yapar (PF her zaman flag işaretlemez).
    """
    flags = {
        "chiller_free": False, "pool": False, "gym": False, "central_ac": False,
        "covered_parking": False, "balcony": False, "pets_allowed": False,
        "built_in_wardrobes": False, "kitchen_appliances": False,
        "security_24_7": False, "concierge": False, "shared_pool": False,
        "private_pool": False, "maid_room": False,
    }

    # 1) PF amenity flag listesi
    for a in (amenities_list or []):
        code = a.get("code", "")
        name_low = (a.get("name") or "").lower()
        key = AMENITY_CODE_MAP.get(code)
        if key and key in flags:
            flags[key] = True
        # Name-based güvenlik ağı (yeni kod gelirse)
        if "pool" in name_low:
            flags["pool"] = True
            if "shared pool" in name_low:
                flags["shared_pool"] = True
            if "private pool" in name_low:
                flags["private_pool"] = True
        if "gym" in name_low or "fitness" in name_low:
            flags["gym"] = True
        if "concierge" in name_low:
            flags["concierge"] = True
        if "central a/c" in name_low or "central ac" in name_low:
            flags["central_ac"] = True
        if "kitchen appliance" in name_low or "fitted kitchen" in name_low:
            flags["kitchen_appliances"] = True
        if "wardrobe" in name_low:
            flags["built_in_wardrobes"] = True
        if "security" in name_low:
            flags["security_24_7"] = True
        if "covered parking" in name_low or "basement parking" in name_low:
            flags["covered_parking"] = True
        if "balcony" in name_low:
            flags["balcony"] = True
        if "pet" in name_low and "allow" in name_low:
            flags["pets_allowed"] = True

    # 2) Description keyword fallback — PF her zaman amenity flag işaretlemez
    d = (description_text or "").lower()
    for key, keywords in AMENITY_KEYWORDS.items():
        if not flags.get(key) and any(kw in d for kw in keywords):
            flags[key] = True

    # 3) Chiller free — EN GENİŞ keyword pattern (description'da çok farklı yazımlar var)
    needles_cf = [
        "chiller free", "chiller-free", "chillerfree",
        "free cooling", "cooling free", "free chiller", "free of chiller",
        "no chiller", "no district cooling", "no cooling charges", "no cooling fees",
        "no chiller charges", "no chiller fees",
        "chiller included", "cooling included", "district cooling included",
        "chiller free of charge", "chiller is free",
        "all bills included", "all utilities included", "utilities included",
        "bills included", "inclusive of chiller", "inclusive of cooling",
        "tenant only pays dewa", "only dewa", "tenant pays dewa only",
        "no dewa cooling", "dewa only", "only pay dewa",
        "no empower", "no emicool", "no district",
    ]
    if any(n in d for n in needles_cf):
        flags["chiller_free"] = True

    # 4) Pets — EN GENİŞ pattern
    if not flags["pets_allowed"]:
        pet_needles = [
            "pets allowed", "pet allowed", "pet-allowed",
            "pet-friendly", "pet friendly", "petfriendly",
            "cats and dogs welcome", "cats welcome", "dogs welcome",
            "pet welcome", "pets welcome", "pet ok", "pets ok",
            "pet ok'd", "pets accepted", "pet accepted",
            "small pets allowed", "small pets ok",
            "animal friendly", "animals allowed", "animals welcome",
        ]
        if any(k in d for k in pet_needles):
            flags["pets_allowed"] = True

    # 5) Chiller paid by landlord (extra flag) — genişletildi
    flags["chiller_paid_by_landlord"] = any(p in d for p in [
        "chiller included", "chiller free of charge", "chiller paid by",
        "cooling included", "cooling paid by", "landlord pays chiller",
        "landlord pays cooling", "owner pays chiller", "owner pays cooling",
        "free of chiller fees", "no chiller bills",
    ])

    # 6) Pool detayı
    if not flags["pool"]:
        if any(k in d for k in ["swimming pool", "shared pool", "rooftop pool", "infinity pool", "olympic pool", "lap pool"]):
            flags["pool"] = True

    # 7) Covered parking — genişletildi
    if not flags["covered_parking"]:
        if any(k in d for k in [
            "covered parking", "basement parking", "underground parking",
            "indoor parking", "garage parking", "private parking", "dedicated parking",
            "reserved parking", "allocated parking", "1 parking", "2 parking",
            "1 car parking", "parking included", "parking space",
        ]):
            flags["covered_parking"] = True

    # 8) Security
    if not flags["security_24_7"]:
        if any(k in d for k in [
            "24 hour security", "24/7 security", "24-hour security",
            "round-the-clock security", "round the clock security",
            "cctv", "security camera", "guard", "patrol",
            "doorman", "secure building", "secure access",
        ]):
            flags["security_24_7"] = True

    # 9) Concierge
    if not flags["concierge"]:
        if any(k in d for k in [
            "concierge", "front desk", "reception desk", "reception",
            "lobby attendant", "lobby manager", "valet",
        ]):
            flags["concierge"] = True

    # 10) Gym
    if not flags["gym"]:
        if any(k in d for k in [
            "fully equipped gym", "well-equipped gym", "modern gym",
            "fitness center", "fitness centre", "fitness club",
            "shared gym", "private gym", "spor salonu",
            "gymnasium", "health club", "workout",
        ]):
            flags["gym"] = True

    # 11) Balcony
    if not flags["balcony"]:
        if any(k in d for k in [
            "balcony", "balkon", "terrace", "verandah", "veranda",
            "private terrace", "outdoor space",
        ]):
            flags["balcony"] = True

    return flags


def detect_payment_cheques(description: str):
    """Çek sayısı parse — EN GENİŞ pattern. PF/Bayut/Dubizzle description'da
    çek sayısı çok farklı yazımlarda gelir.
    Returns: (cheques, negotiable) — cheques None ise belirtilmemiş.
    """
    if not description:
        return None, False
    d = description.lower()
    negotiable = any(k in d for k in [
        "negotiable", "flexible payment", "flexible chq", "flexible cheque",
        "payment flexible", "cheques flexible", "negotiable payment",
        "payment plan negotiable", "flexible terms",
    ])

    # Number word → digit map
    word_to_num = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
        "single": 1,
    }

    cheques = None
    candidates = []

    # 1) Explicit digit + cheque variant: "4 cheques", "2 chq", "6 chqs", "1 cheque"
    for m in re.finditer(r"(\d+)\s*(?:x\s*)?(?:chq|chqs|chequ|cheq|cheques?|chk|chks?|pdc|pdcs?)\b", d):
        n = int(m.group(1))
        if 1 <= n <= 12: candidates.append(n)

    # 2) "in N cheques" / "by N chq" / "into N installments"
    for m in re.finditer(r"(?:in|by|into|over|via|on|with)\s+(\d+)\s*(?:chq|chequ|cheq|chk|installments?|payments?|pdc)", d):
        n = int(m.group(1))
        if 1 <= n <= 12: candidates.append(n)

    # 3) "N payments" / "N installments"
    for m in re.finditer(r"(\d+)\s*(?:payments?|installments?)\b", d):
        n = int(m.group(1))
        if 1 <= n <= 12: candidates.append(n)

    # 4) Word + cheque: "four cheques", "two chq", "single cheque"
    for word, num in word_to_num.items():
        if re.search(rf"\b{word}\s+(?:chq|chequ|cheq|chk|cheques?|payments?|installments?|pdc)\b", d):
            candidates.append(num)

    # 5) "Payable in N", "Pay N times"
    for m in re.finditer(r"(?:payable\s+in|pay(?:able)?\s+in|cheques?:?\s*|chq:?\s*|chks?:?\s*|payment:?\s*)(\d+)", d):
        n = int(m.group(1))
        if 1 <= n <= 12: candidates.append(n)

    # 6) "cheques: 4" / "no. of cheques: 4" / "cheques (4)"
    for m in re.finditer(r"(?:cheques?|chq|chks?|installments?)\s*[:\-=]\s*(\d+)", d):
        n = int(m.group(1))
        if 1 <= n <= 12: candidates.append(n)

    if candidates:
        cheques = max(candidates)  # En liberal — birden fazla bulunduysa büyüğü
    else:
        # 7) Implicit ödeme keyword
        if re.search(r"\b(monthly|month-?to-?month|per month|each month|every month)\b", d) and "chequ" not in d:
            cheques = 12
        elif re.search(r"\b(quarter(?:ly)?|every\s+3\s+months?|every\s+three\s+months?)\b", d):
            cheques = 4
        elif re.search(r"\b(bi-?annual(?:ly)?|semi-?annual(?:ly)?|half-?yearly|every\s+6\s+months?|every\s+six\s+months?|twice\s+a\s+year)\b", d):
            cheques = 2
        elif re.search(r"\b(annual(?:ly)?|yearly|year-?to-?year|single\s+payment|one\s+payment|1\s*payment|single\s+chequ|one\s+chequ|annual\s+rent|paid\s+annually|pay\s+annually|one\s+shot|full\s+payment|advance\s+payment|paid\s+upfront|payable\s+in\s+advance)\b", d):
            cheques = 1
        # 8) "PDC" alone — UAE'de Post Dated Cheque default 1 ama 4 olabilir, atla
        # 9) "rent year" / "annual basis" → 1
        elif re.search(r"\b(annual\s+basis|year(?:ly)?\s+basis|paid\s+in\s+full)\b", d):
            cheques = 1
    return cheques, negotiable


def parse_listing(html_path: Path) -> dict:
    html = html_path.read_text()
    data = extract_next_data(html)
    pp = data["props"]["pageProps"]
    prop = pp["propertyResult"]["property"]

    lid = str(prop.get("id"))
    share_url = prop.get("share_url") or ""

    loc = prop.get("location") or {}
    coords = loc.get("coordinates") or {}
    lat = coords.get("lat") or coords.get("latitude")
    lng = coords.get("lon") or coords.get("longitude")
    full_name = loc.get("full_name") or ""
    name_parts = [p.strip() for p in full_name.split(",")]
    # full_name pattern: "Al Sahab 2, Al Sahab, Dubai Marina, Dubai"
    # Bina = ilk, mahalle = sondan ikinci
    building_name = name_parts[0] if name_parts else None
    community = name_parts[-2] if len(name_parts) >= 2 else None
    sub_area = name_parts[1] if len(name_parts) >= 3 else None

    # FIX: address_full bazen "Dubai Marina, Dubai" gibi geliyor — bina ismi community ile aynı
    # Description'da "in the Marina Crown" gibi gerçek bina ismi geçiyorsa, ondan al
    if building_name and building_name.lower() in ("dubai marina", "jumeirah beach residence", "jbr", "bluewaters", "bluewaters island"):
        desc_text = re.sub(r"<[^>]+>", "", prop.get("description") or "")[:1000]
        # "in the X tower" / "at X" / "in X tower" / "Apartment for Rent in X" pattern
        for pat in [
            r"(?:apartment for rent in|located in|rent in the|at the|in the)\s+([A-Z][a-zA-Z0-9 ]+?(?:Tower|Building|Residence|Crown|Heights|Bay|Sail|Wharf|Diamond \d|Diamond)),",
            r"in (the )?([A-Z][a-zA-Z0-9 ]+?(?:Tower|Crown|Residence|Heights|Bay)),\s*Dubai",
        ]:
            m = re.search(pat, desc_text, re.IGNORECASE)
            if m:
                cand = (m.group(1) if not m.group(1) or m.group(1).strip().lower() != "the" else m.group(2)).strip()
                if cand and cand.lower() not in ("dubai marina", "jumeirah beach residence"):
                    building_name = cand
                    break

    price = prop.get("price") or {}
    val = price.get("value")
    # Ödeme periyodu: yearly/monthly/quarterly/weekly. PF gerçek field: "period" (NOT "frequency").
    # 2026-06-09: 1253 ilan monthly olarak gelmişti ama "frequency" arandığı için yearly damgalanmıştı — fix.
    freq = str(price.get("period") or price.get("frequency") or "yearly").lower()
    if freq in ("monthly", "month", "m"):
        monthly = val
        yearly = (val * 12) if val else None
        price_period = "monthly"
    elif freq in ("weekly", "week", "w"):
        monthly = round(val * 4.33, 2) if val else None
        yearly = round(val * 52) if val else None
        price_period = "weekly"
    elif freq in ("quarterly", "quarter", "q"):
        monthly = round(val / 3, 2) if val else None
        yearly = (val * 4) if val else None
        price_period = "quarterly"
    else:
        yearly = val
        monthly = round(val / 12, 2) if val else None
        price_period = "yearly"
    price_unknown = (yearly is None or yearly == 0 or price.get("is_hidden"))

    size = prop.get("size") or {}
    sqft = size.get("value")
    size_unknown = sqft is None or sqft == 0
    m2 = round(sqft * SQFT_TO_M2, 2) if sqft else None

    try:
        bedrooms = int(prop.get("bedrooms") or 0)
    except (ValueError, TypeError):
        bedrooms = 0
    try:
        bathrooms = float(prop.get("bathrooms") or 0)
    except (ValueError, TypeError):
        bathrooms = 0

    furn = str(prop.get("furnished") or "").lower()
    if furn == "yes":
        furnishing = "furnished"
    elif furn == "no":
        furnishing = "unfurnished"
    elif "partial" in furn or "semi" in furn:
        furnishing = "partial"
    else:
        furnishing = "unknown"

    description = prop.get("description") or ""
    description_text = re.sub(r"<[^>]+>", "", description).strip()

    amenities = parse_amenities(prop.get("amenities") or [], description_text)
    cheques, negotiable = detect_payment_cheques(description_text)

    # Available from — gerçek PF field: rental_availability_date (ISO format)
    available_from = (
        prop.get("rental_availability_date")
        or prop.get("availability_date")
        or prop.get("available_from")
    )

    agent_raw = prop.get("agent") or {}
    broker_raw = prop.get("broker") or {}
    langs = agent_raw.get("languages")
    if isinstance(langs, list):
        langs = [l if isinstance(l, str) else (l.get("language") if isinstance(l, dict) else None) for l in langs]
        langs = [l for l in langs if l]
    agent = {
        "name": agent_raw.get("name"),
        "agency": broker_raw.get("name"),
        "phone": broker_raw.get("phone"),
        "whatsapp": None,
        "languages": langs or None,
        "is_super_agent": bool(agent_raw.get("is_super_agent")),
    }

    images_data = prop.get("images") or {}
    image_urls = []
    for img in (images_data.get("property") or []):
        url = img.get("full") or img.get("large") or img.get("medium") or img.get("small")
        if url:
            image_urls.append(url)

    listed_date = prop.get("listed_date") or ""
    listed_days_ago = None
    try:
        dt = datetime.fromisoformat(str(listed_date).replace("Z", "+00:00"))
        listed_days_ago = (datetime.now(timezone.utc) - dt).days
    except Exception:
        pass

    # RERA + permit — gerçek PF yapısı: prop.rera.{number,authority_name,issued_license_number,permit_validation_url}
    rera = prop.get("rera") or {}
    licenses = prop.get("licenses") or []
    broker_license_no = None
    for lc in licenses:
        if isinstance(lc, dict) and lc.get("license_type") == "brn":
            broker_license_no = lc.get("license_number")
            break
    regulatory = {
        "reference": prop.get("reference"),
        "listed_days_ago": listed_days_ago,
        "broker_license": broker_license_no or broker_raw.get("license_number"),
        "agency_license": broker_raw.get("dld_id") or rera.get("issued_license_number"),
        "zone_name": loc.get("name"),
        "dld_permit": rera.get("number") or prop.get("permit_number"),
        "rera_authority": rera.get("authority_name"),
        "permit_validation_url": rera.get("permit_validation_url"),
    }

    pcd = pp.get("priceComparisonsData") or {}
    pcd_attrs = pcd.get("attributes", {})
    overview = pcd_attrs.get("overview", {})
    market_data = {
        "price_vs_average_pct": overview.get("priceDifference"),
        "size_vs_average_pct": overview.get("areaDifference"),
        "area_average_rent": overview.get("priceAverage"),
        "area_average_size_sqft": overview.get("areaAverage"),
    }

    # 2026-06-09: pets_allowed must_have'den çıkarıldı (panelde filtre — bazı ilanlarda flag eksik olabilir).
    # max_90k_aed → max_160k_aed (yearly tavanı 160k'ya yükseldi).
    must = {
        "size_min_70m2": (m2 is not None and m2 >= MIN_SIZE_M2),
        "min_2_bathrooms": (bathrooms >= MIN_BATHROOMS),
        "max_160k_aed": (yearly is not None and yearly <= MAX_PRICE_AED),
        "br_1_or_2": bedrooms in ALLOWED_BR,
    }
    must["all_passed"] = all(must.values())

    return {
        "listing_id": lid,
        "listing_url": share_url,
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "building_name": building_name,
        "community": community,
        "sub_area": sub_area,
        "address_full": full_name,
        "coordinates": {"lat": lat, "lng": lng},
        "price_aed_yearly": yearly,
        "price_aed_monthly": monthly,
        "price_period": price_period,
        "price_unknown": bool(price_unknown),
        "size_sqft": sqft,
        "size_m2": m2,
        "size_unknown": size_unknown,
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "furnishing": furnishing,
        "payment_cheques": cheques,
        "payment_negotiable": negotiable,
        "available_from": available_from,
        "amenities": amenities,
        "agent": agent,
        "description_full": description_text[:5000],
        "images": image_urls,
        "regulatory": regulatory,
        "market_data": market_data,
        "must_have_check": must,
    }


def main():
    listings = []
    failed = []
    for html_file in sorted(RAW_DIR.glob("listing_*.html")):
        try:
            parsed = parse_listing(html_file)
            (PARSED_DIR / f"{parsed['listing_id']}.json").write_text(
                json.dumps(parsed, indent=2, ensure_ascii=False)
            )
            listings.append(parsed)
            print(
                f"✓ {parsed['building_name']:25s} | "
                f"{parsed['price_aed_yearly']:>6} AED | "
                f"{parsed['size_m2']:>5} m² | "
                f"{parsed['bedrooms']}BR/{parsed['bathrooms']}BA | "
                f"pets={parsed['amenities']['pets_allowed']} | "
                f"chiller_free={parsed['amenities']['chiller_free']} | "
                f"passes={parsed['must_have_check']['all_passed']}"
            )
        except Exception as e:
            failed.append({"file": str(html_file), "error": str(e)})
            print(f"✗ {html_file.name}: {e}", file=sys.stderr)

    combined = {
        "metadata": {
            "scrape_date": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "scraper_version": "0.1-pilot",
        },
        "statistics": {
            "total": len(listings),
            "passed_must_have": sum(1 for l in listings if l["must_have_check"]["all_passed"]),
            "failed": len(failed),
        },
        "listings": listings,
        "errors": failed,
    }
    (PARSED_DIR / "listings.json").write_text(json.dumps(combined, indent=2, ensure_ascii=False))
    print(f"\nParsed {len(listings)}, must-have passed: {combined['statistics']['passed_must_have']}")


if __name__ == "__main__":
    main()
