#!/usr/bin/env python3
"""Lokal Claude'dan gelen developer + year_completed verisini research dosyalarına merge eder.

Beklenen input: data/building_developer_year.json
Format:
{
  "buildings": [
    {
      "key": "dubai-marina__cascades-tower",
      "community": "Dubai Marina",
      "building_name": "Cascades Tower",
      "developer": "DAMAC Properties",
      "year_completed": 2012,
      "source": "https://www.bayut.com/buildings/cascades-tower/",
      "confidence": "high"
    }
  ]
}

Davranış: her bina için research dosyası varsa developer + year_completed alanlarını set eder.
Mevcut değer "DenedimAmaYok" ise overwrite. Mevcut değer gerçek bir veri ise: confidence high gelmişse overwrite, değilse skip.
Research dosyası yoksa: shell research json template oluşturur (sadece developer + year_completed dolu).
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path("/home/borsa/projects/dubai-search/homes")
INPUT = ROOT / "data" / "building_developer_year.json"
RESEARCH_DIR = ROOT / "data" / "research"


def slugify(s: str) -> str:
    if not s:
        return ""
    return (s.strip().lower()
            .replace(" ", "-").replace("/", "-").replace(",", "")
            .replace("'", "").replace('"', ''))


def main():
    if not INPUT.exists():
        print(f"❌ Input yok: {INPUT}")
        sys.exit(1)
    data = json.loads(INPUT.read_text())
    buildings = data.get("buildings", [])
    print(f"📥 {len(buildings)} bina developer/year verisi okundu")

    updated = 0
    created = 0
    skipped = 0
    for b in buildings:
        key = b.get("key") or f"{slugify(b.get('community',''))}__{slugify(b.get('building_name',''))}"
        if not key or key == "__":
            continue
        new_dev = b.get("developer")
        new_year = b.get("year_completed")
        new_src = b.get("source")
        new_conf = b.get("confidence", "med")
        if not new_dev and not new_year:
            continue

        rfile = RESEARCH_DIR / f"{key}.json"
        if rfile.exists():
            r = json.loads(rfile.read_text())
            cur_dev = r.get("developer")
            cur_year = r.get("year_completed")
            do_update = False
            # overwrite if missing or DenedimAmaYok or high conf
            if new_dev:
                if not cur_dev or cur_dev == "DenedimAmaYok" or new_conf == "high":
                    r["developer"] = new_dev
                    do_update = True
            if new_year:
                if not cur_year or cur_year == "DenedimAmaYok" or new_conf == "high":
                    r["year_completed"] = new_year
                    do_update = True
            if do_update:
                # eski developer_year format'ı da güncelle (build_panel hala bakıyor)
                parts = []
                if new_dev: parts.append(new_dev)
                if new_year: parts.append(f"({new_year})")
                r["developer_year"] = " ".join(parts) if parts else r.get("developer_year")
                r.setdefault("merge_history", []).append({
                    "ts": datetime.utcnow().isoformat() + "Z",
                    "source": "merge_developer_year.py",
                    "external_source": new_src,
                    "confidence": new_conf,
                })
                rfile.write_text(json.dumps(r, ensure_ascii=False, indent=2))
                updated += 1
            else:
                skipped += 1
        else:
            # Boş shell research oluştur
            r = {
                "building_name": b.get("building_name"),
                "community": b.get("community"),
                "fetched_at": datetime.utcnow().isoformat() + "Z",
                "sources": {"developer_year_external": new_src or ""},
                "developer": new_dev,
                "year_completed": new_year,
                "developer_year": " ".join(filter(None, [new_dev, f"({new_year})" if new_year else None])),
                "scores": {},
                "flags": [],
                "merge_history": [{
                    "ts": datetime.utcnow().isoformat() + "Z",
                    "source": "merge_developer_year.py (shell create)",
                    "external_source": new_src,
                    "confidence": new_conf,
                }],
            }
            rfile.write_text(json.dumps(r, ensure_ascii=False, indent=2))
            created += 1

    print(f"✓ Updated: {updated}")
    print(f"✓ Shell created: {created}")
    print(f"⏭ Skipped (cur değer var, low/med conf): {skipped}")


if __name__ == "__main__":
    main()
