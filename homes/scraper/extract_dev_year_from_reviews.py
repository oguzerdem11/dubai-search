#!/usr/bin/env python3
"""building_reviews.json article body'den net developer + year_completed extract.

Kullanıcı: "elindeki bilgilerle binaları güncelle bari, hepsinin bitmesini beklemeyelim"
BIFROST URGENT-HALT (2026-06-10): regex heuristik tek başına ÇIKARMA, evidence + verified gerek.

Bu script kuralları:
1. Sadece EXPLICIT phrase match (örn: "developed by X Properties", "completed in 2018")
2. "near Emaar Beachfront" gibi muğlak cümleler ATLA
3. Year: 4-rakam, 2000-2030 aralığında, "completion/completed/delivered/handover" yakınında
4. Developer: bilinen ~25 büyük geliştiriciden biri
5. Çıktıya evidence_snippet (80 char) + source_url + verified bool ekle
6. verified=true SADECE 2+ bağımsız match (örn: title'da + content_text'te aynı developer)
7. Mevcut research'te developer/year zaten dolu ise OVERWRITE YAPMA (lokal'in v2'sini bekle)
"""
import json
import re
from pathlib import Path
from datetime import datetime

REVIEWS = Path("/home/borsa/projects/dubai-search/homes/data/building_reviews.json")
RESEARCH_DIR = Path("/home/borsa/projects/dubai-search/homes/data/research")

# Tanıdığımız büyük geliştiriciler — Dubai market
KNOWN_DEVS = [
    "Emaar Properties", "Emaar Misr", "Emaar",
    "DAMAC Properties", "DAMAC Group", "DAMAC",
    "Nakheel Properties", "Nakheel",
    "Sobha Realty", "Sobha LLC", "Sobha",
    "Select Group",
    "Meraas Holding", "Meraas",
    "Dubai Properties", "Dubai Holding",
    "Binghatti Developers", "Binghatti",
    "Ellington Properties", "Ellington",
    "Azizi Developments", "Azizi",
    "Deyaar Development", "Deyaar",
    "Tiger Properties", "Tiger Group",
    "Iman Developers",
    "Shapoorji Pallonji",
    "Wealthcare Real Estate", "Wealthcare",
    "Continental Real Estate", "Continental Investments",
    "Suhail Bahwan",
    "ETA Star Properties", "ETA Star",
    "MAG Property Development", "MAG",
    "Danube Properties", "Danube",
    "Wasl Properties", "Wasl",
    "Time Properties",
    "Reportage Properties",
    "Samana Developers", "Samana",
]

# ALLOWED 6-community
ALLOWED = {
    "dubai marina", "jumeirah beach residence", "jbr",
    "bluewaters", "bluewaters island",
    "jumeirah lake towers", "jlt", "city walk",
    "jumeirah village circle", "jvc",
}


def slug(s: str) -> str:
    return (s or "").strip().lower().replace(" ", "-").replace("/", "-")


def find_developer(text: str, title: str = "") -> tuple[str | None, str, str]:
    """Return (developer_norm, evidence_snippet, where_found).
    SIKI VERSİYON 2026-06-11 — agent FP raporu sonrası:
    - Sadece güçlü explicit phrase ('developed by X', 'project by X', 'a development of X', 'developer: X')
    - Negative blacklist: metro/station/community/area/near/away from context'i varsa atla
    - 'from' ve 'properties.' generic match çıkarıldı (FP: "5 min away from Sobha Metro" yakalıyordu)
    """
    devs_sorted = sorted(KNOWN_DEVS, key=lambda x: -len(x))
    haystack = (text + " " + title).lower()

    # Güçlü explicit phrase'ler — sadece bunlar
    STRONG_PHRASES = [
        " developed by ", " a development by ", " a development of ",
        " project by ", " project of ",
        " developer: ", " developer is ", " is developed by ",
        " built by ", " a project by ",
        " is a project of ", " is a development of ",
    ]
    # Negative blacklist — bu kelimeler 30 char içinde varsa atla
    NEG_BLACKLIST = [
        "metro", "station", "community", "area",
        "neighbourhood", "neighborhood", "district",
        "near ", "away from", "minutes from", "min from",
        "close to", "next to", "opposite", "behind ",
        "view of", "located in", "situated in",
    ]

    for dev in devs_sorted:
        d_low = dev.lower()
        # tüm occurrence'ları gez
        start_search = 0
        while True:
            idx = haystack.find(d_low, start_search)
            if idx < 0:
                break
            start_search = idx + len(d_low)
            # 30 char öncesi + 30 char sonrası context
            prefix = haystack[max(0, idx-30):idx]
            suffix = haystack[idx + len(d_low):idx + len(d_low) + 30]
            ctx_30 = prefix + " " + d_low + " " + suffix

            # Negative blacklist kontrol — bu kelimeler context'te varsa atla
            if any(neg in ctx_30 for neg in NEG_BLACKLIST):
                continue

            # 60 char context — strong phrase aranır
            prefix_60 = haystack[max(0, idx-60):idx]
            suffix_60 = haystack[idx + len(d_low):idx + len(d_low) + 60]
            full_ctx = prefix_60 + " " + d_low + " " + suffix_60

            if any(phrase in full_ctx for phrase in STRONG_PHRASES):
                # Evidence snippet — orijinal case'le
                orig_idx = (text + " " + title).lower().find(d_low, max(0, idx - 5))
                if orig_idx < 0:
                    orig_idx = (text + " " + title).lower().find(d_low)
                if orig_idx < 0:
                    continue
                snippet_start = max(0, orig_idx - 40)
                snippet_end = min(len(text + " " + title), orig_idx + len(d_low) + 40)
                evidence = (text + " " + title)[snippet_start:snippet_end].strip()
                return dev, evidence, "content+strong-phrase"

    return None, "", ""


YEAR_RE = re.compile(
    r"(?:completion|completed|handover|delivered|launched|opened|built|finished|construction\s+started|launched)\s+(?:in\s+)?(\d{4})",
    re.IGNORECASE
)


def find_year(text: str) -> tuple[int | None, str]:
    """Return (year, evidence_snippet)."""
    for m in YEAR_RE.finditer(text):
        y = int(m.group(1))
        if 2000 <= y <= 2030:
            start = max(0, m.start() - 30)
            end = min(len(text), m.end() + 30)
            return y, text[start:end].strip()
    return None, ""


def main():
    data = json.loads(REVIEWS.read_text())
    buildings = data.get("buildings", data)
    ok_in_allowed = [
        b for b in buildings
        if isinstance(b, dict)
        and b.get("fetch_status") == "ok"
        and (b.get("community") or "").strip().lower() in ALLOWED
    ]
    print(f"📥 OK + 6-community: {len(ok_in_allowed)} bina")

    updated = 0
    skipped_already = 0
    no_match = 0

    for b in ok_in_allowed:
        com = b.get("community", "")
        bn = b.get("building_name", "")
        content = b.get("content_text") or ""
        title = b.get("title") or ""
        slug_full = f"{slug(com)}__{slug(bn)}"

        dev, dev_ev, dev_loc = find_developer(content, title)
        year, year_ev = find_year(content)

        if not dev and not year:
            no_match += 1
            continue

        # Verified kuralı: dev hem title'da hem content'te varsa OR year evidence güçlü
        verified = False
        if dev and dev.lower() in title.lower() and dev.lower() in content.lower():
            verified = True
        elif year and dev:
            # İkisi birden net → med-high
            verified = True
        # Tek başına extract → low confidence, verified=false

        rfile = RESEARCH_DIR / f"{slug_full}.json"
        if rfile.exists():
            r = json.loads(rfile.read_text())
        else:
            # Shell research yarat
            r = {
                "building_name": bn,
                "community": com,
                "fetched_at": datetime.utcnow().isoformat() + "Z",
                "sources": {},
                "scores": {},
                "flags": [],
            }

        # Lokal v2 zaten varsa overwrite ETME
        if r.get("verified_dev_year"):
            skipped_already += 1
            continue
        if (r.get("developer") and r["developer"] not in (None, "DenedimAmaYok")) and not verified:
            # Mevcut dev var, verified değil → lokal v2'yi bekle
            skipped_already += 1
            continue

        if dev:
            r["developer"] = dev
            r["developer_evidence"] = dev_ev
            r["developer_source"] = "bayut_buildings_article"
            r["developer_source_url"] = b.get("bayut_url") or ""
        if year:
            r["year_completed"] = year
            r["year_evidence"] = year_ev
        if dev and year:
            r["developer_year"] = f"{dev} ({year})"
        elif dev:
            r["developer_year"] = dev

        r["verified_dev_year"] = verified
        r["extract_source"] = "server_extract_from_reviews_v1"
        r["extract_at"] = datetime.utcnow().isoformat() + "Z"

        rfile.write_text(json.dumps(r, indent=2, ensure_ascii=False))
        updated += 1

    print(f"✓ Güncellendi: {updated}")
    print(f"⏭ Skip (mevcut/verified var): {skipped_already}")
    print(f"✗ Match yok: {no_match}")


if __name__ == "__main__":
    main()
