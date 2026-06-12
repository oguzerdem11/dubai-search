#!/usr/bin/env python3
"""Aynı daireyi farklı listing_id ile yayınlamış emlakçıları tespit.

Kriter:
- Aynı bina + bedrooms + bathrooms + size_m2 (±2m² bucket) → potansiyel grup
- Grup içinde fiyat range ≤5000 AED VE furnishing eşleşiyor → STRONG (kesin aynı daire)
- Fiyat range ≤5000 AED ama furnishing farklı/karışık → MEDIUM (muhtemelen aynı, emlakçı farklı detay yazmış)
- Fiyat range >5000 AED → WEAK (yakın değil, ayrı daireler olabilir)

Her ilana eklenir:
- duplicate_group_id: grup key (string hash)
- duplicate_strength: STRONG / MEDIUM / WEAK / null
- duplicate_listing_ids: aynı gruptaki DİĞER listing_id'ler
"""
import json
import hashlib
from collections import defaultdict
from pathlib import Path

PARSED = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")


def main():
    with open(PARSED) as f:
        data = json.load(f)
    listings = data.get("listings", data) if isinstance(data, dict) else data

    # Eleyici geçen ilanlar (2026-06-09: yeni must_have_check şeması)
    def passes(L):
        mh = L.get("must_have_check", {})
        return bool(mh.get("all_passed"))

    # Bina ismi normalize — case insensitive + boşluk/parantez/punctuation çıkar
    import re as _re
    def norm_bn(name):
        s = (name or "").lower()
        # parantez içeriklerini çıkar (Cluster Y), (Tower A), vs.
        s = _re.sub(r"\([^)]*\)", "", s)
        # punctuation → space
        s = _re.sub(r"[^\w\s]", " ", s)
        # birden fazla boşluğu tek boşluğa
        s = _re.sub(r"\s+", " ", s).strip()
        return s

    # Hedef community: hepsi (8 bölge)
    TARGET_COMMUNITIES = {
        "dubai marina", "jumeirah beach residence", "jumeirah lake towers",
        "business bay", "downtown dubai", "palm jumeirah", "bluewaters island",
        "bluewaters", "city walk", "jbr", "jlt",
    }

    # Grupla
    groups = defaultdict(list)
    for L in listings:
        community_lower = (L.get("community") or "").lower()
        if not any(t in community_lower for t in TARGET_COMMUNITIES):
            continue
        if not passes(L):
            continue
        bn = norm_bn(L.get("building_name"))
        if not bn:
            continue
        br = L.get("bedrooms")
        bath = int(L.get("bathrooms") or 0)  # 2.0 → 2 normalize
        size_m2 = L.get("size_m2") or 0
        size_bucket = round(size_m2 / 2) * 2  # 2m² bucket
        key = (bn, br, bath, size_bucket)
        groups[key].append(L)

    # Önce mevcut duplicate alanları temizle (idempotent)
    for L in listings:
        L.pop("duplicate_group_id", None)
        L.pop("duplicate_strength", None)
        L.pop("duplicate_listing_ids", None)
        L.pop("duplicate_count", None)

    strong, medium, weak = 0, 0, 0
    for key, lst in groups.items():
        if len(lst) < 2:
            continue
        # Strength
        prices = sorted(L.get("price_aed_yearly", 0) for L in lst)
        price_range = prices[-1] - prices[0] if prices else 0
        furn_set = set(L.get("furnishing", "unknown") for L in lst)

        if price_range <= 5000:
            if len(furn_set) == 1:
                strength = "STRONG"
                strong += 1
            else:
                strength = "MEDIUM"
                medium += 1
        else:
            strength = "WEAK"
            weak += 1

        # Group ID (deterministic)
        gid = hashlib.md5(f"{key[0]}|{key[1]}|{key[2]}|{key[3]}".encode()).hexdigest()[:8]

        ids = [L.get("listing_id") for L in lst]
        for L in lst:
            other_ids = [i for i in ids if i != L.get("listing_id")]
            L["duplicate_group_id"] = gid
            L["duplicate_strength"] = strength
            L["duplicate_count"] = len(lst)
            L["duplicate_listing_ids"] = other_ids

    print(f"Duplicate grupları: STRONG={strong}, MEDIUM={medium}, WEAK={weak}")
    total_marked = sum(1 for L in listings if L.get("duplicate_group_id"))
    print(f"Toplam işaretlenen ilan: {total_marked}")

    # Kaydet
    if isinstance(data, dict):
        data["listings"] = listings
    else:
        data = listings
    with open(PARSED, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"✓ listings.json güncellendi")


if __name__ == "__main__":
    main()
