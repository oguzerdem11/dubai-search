#!/usr/bin/env python3
"""Fotoğraf hash'i (pHash) ile gerçek duplicate tespiti.

Aynı bina/size/BR grupları içindeki ilanların ilk 3 fotoğrafını indir,
pHash hesapla, hamming distance ≤8 ise duplicate işaretle.

Cache: data/photo_hashes/<listing_id>.json — pHash hesabı tekrar etmez.
"""
import json
import io
import hashlib
import urllib.request
from collections import defaultdict
from pathlib import Path
from PIL import Image
import imagehash

PARSED = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")
CACHE_DIR = Path("/home/borsa/projects/dubai-search/homes/data/photo_hashes")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
MAX_PHOTOS_PER_LISTING = 3  # İlk 3 fotoğraf yeter
HAMMING_THRESHOLD = 8  # ≤8 = aynı görüntü (perceptual)


def fetch_image(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def compute_phash(image_bytes: bytes) -> str | None:
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = img.convert("RGB")
        h = imagehash.phash(img, hash_size=16)  # 256-bit hash
        return str(h)
    except Exception as e:
        return None


def hashes_for_listing(lid: str, image_urls: list) -> list:
    """Cache'den oku veya indir + hash."""
    cache_path = CACHE_DIR / f"{lid}.json"
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text()).get("hashes", [])
        except Exception:
            pass

    hashes = []
    for url in image_urls[:MAX_PHOTOS_PER_LISTING]:
        try:
            img_bytes = fetch_image(url)
            h = compute_phash(img_bytes)
            if h:
                hashes.append(h)
        except Exception as e:
            continue

    cache_path.write_text(json.dumps({"listing_id": lid, "hashes": hashes}))
    return hashes


def hamming(h1: str, h2: str) -> int:
    return imagehash.hex_to_hash(h1) - imagehash.hex_to_hash(h2)


def main():
    with open(PARSED) as f:
        data = json.load(f)
    listings = data.get("listings", data) if isinstance(data, dict) else data

    def passes(L):
        mh = L.get("must_have_check", {})
        return all([mh.get("size_min_70m2"), mh.get("min_2_bathrooms"),
                    mh.get("pets_allowed"), mh.get("max_90k_aed"), mh.get("br_1_or_2")])

    # Sadece duplicate_group_id'si olan ilanlarda fotoğraf karşılaştırması yap
    # (detect_duplicates.py önce çalıştırılmış olmalı)
    target = [L for L in listings
              if L.get("community") in ("Dubai Marina", "Jumeirah Beach Residence")
              and passes(L) and L.get("duplicate_group_id")]
    print(f"Fotoğraf hash'i hesaplanacak ilan: {len(target)}")

    # Hash'leri hesapla
    listing_hashes = {}
    for i, L in enumerate(target, 1):
        lid = L.get("listing_id")
        urls = L.get("images") or []
        if not urls:
            continue
        hashes = hashes_for_listing(lid, urls)
        if hashes:
            listing_hashes[lid] = hashes
        if i % 10 == 0:
            print(f"  {i}/{len(target)}")

    print(f"\nHash hesaplandı: {len(listing_hashes)} / {len(target)}")

    # Grup içinde fotoğraf karşılaştırması
    groups = defaultdict(list)
    for L in target:
        groups[L["duplicate_group_id"]].append(L)

    photo_strong, photo_diff = 0, 0
    for gid, lst in groups.items():
        # Tüm pair'leri karşılaştır
        ids = [L["listing_id"] for L in lst]
        photo_match_pairs = []  # [(id1, id2, min_distance)]
        photo_diff_pairs = []
        for i, lid1 in enumerate(ids):
            for lid2 in ids[i+1:]:
                h1 = listing_hashes.get(lid1, [])
                h2 = listing_hashes.get(lid2, [])
                if not h1 or not h2:
                    continue
                # En küçük hamming distance pair'i bul
                min_d = min(hamming(a, b) for a in h1 for b in h2)
                if min_d <= HAMMING_THRESHOLD:
                    photo_match_pairs.append((lid1, lid2, min_d))
                else:
                    photo_diff_pairs.append((lid1, lid2, min_d))

        # photo_match var → aynı fotoğraf
        # photo_diff var → kesin farklı
        for lid1, lid2, d in photo_match_pairs:
            # Her iki ilan için kayıt
            for L in lst:
                if L["listing_id"] in (lid1, lid2):
                    L.setdefault("photo_matches", []).append({
                        "other_id": lid2 if L["listing_id"] == lid1 else lid1,
                        "min_distance": d,
                    })
            photo_strong += 1
        for lid1, lid2, d in photo_diff_pairs:
            for L in lst:
                if L["listing_id"] in (lid1, lid2):
                    L.setdefault("photo_diffs", []).append({
                        "other_id": lid2 if L["listing_id"] == lid1 else lid1,
                        "min_distance": d,
                    })
            photo_diff += 1

    print(f"\nFotoğraf karşılaştırması:")
    print(f"  AYNI FOTOĞRAF pair: {photo_strong} (kesin duplicate)")
    print(f"  FARKLI FOTOĞRAF pair: {photo_diff} (farklı daire, aynı bina)")

    # Her ilan için confirmed_duplicate flag
    confirmed = 0
    for L in target:
        if L.get("photo_matches"):
            L["confirmed_duplicate"] = True
            confirmed += 1
    print(f"  Confirmed duplicate ilan: {confirmed}")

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
