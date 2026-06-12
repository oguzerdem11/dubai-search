#!/usr/bin/env python3
"""Pasif ilanları listings.json'dan SİL.

2026-06-12 Oğuz: "pasif olanı direkt sil derim bence" (A seçeneği)

Akış:
1. data/active_status.json'dan active=false olan listing_id'leri al
2. data/parsed/listings.json'dan bu listing_id'lere sahip kayıtları sil
3. (Opsiyonel) silinen ilanları data/archive/inactive_<date>.json'a yedek tutarak sil
   — büyük data kaybı riskine karşı; geri yüklemek istersek arşivden okuruz
4. Build_panel artık "yayından kalkmış X ilan render edilmeyecek" mesajı atmaz

Çalıştırma:
  python3 scraper/cleanup_inactive.py        # arşivle + sil
  python3 scraper/cleanup_inactive.py --dry  # sadece raporla
"""
import json
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path("/home/borsa/projects/dubai-search/homes")
LISTINGS = ROOT / "data" / "parsed" / "listings.json"
STATUS = ROOT / "data" / "active_status.json"
ARCHIVE_DIR = ROOT / "data" / "archive"
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)


def main():
    dry = "--dry" in sys.argv

    if not STATUS.exists():
        print(f"✗ active_status.json yok: {STATUS}")
        return 1
    if not LISTINGS.exists():
        print(f"✗ listings.json yok: {LISTINGS}")
        return 1

    status = json.loads(STATUS.read_text())
    inactive_ids = {lid for lid, info in status.items() if info.get("active") is False}
    print(f"Pasif olarak işaretli: {len(inactive_ids)} listing_id")

    data = json.loads(LISTINGS.read_text())
    listings = data.get("listings", data)
    before = len(listings)

    to_remove = [l for l in listings if l.get("listing_id") in inactive_ids]
    keep = [l for l in listings if l.get("listing_id") not in inactive_ids]
    after = len(keep)

    print(f"listings.json toplam: {before}")
    print(f"Silinecek (active=false + listings'te var): {len(to_remove)}")
    print(f"Kalacak: {after}")

    if not to_remove:
        print("Hiç silinecek ilan yok, çıkıyor.")
        return 0

    if dry:
        print("\n--dry mode — değişiklik yapılmadı. Örnek silinecekler:")
        for l in to_remove[:5]:
            print(f"  {l.get('listing_id')} | {l.get('community')} | {(l.get('building_name') or '')[:40]}")
        return 0

    # Arşivle (geri yükleme için)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    archive_path = ARCHIVE_DIR / f"inactive_listings_{stamp}.json"
    archive_path.write_text(json.dumps({
        "archived_at": datetime.utcnow().isoformat() + "Z",
        "count": len(to_remove),
        "reason": "check_active.py: HEAD 404/410",
        "listings": to_remove,
    }, indent=2, ensure_ascii=False))
    print(f"✓ Arşivlendi: {archive_path.name} ({len(to_remove)} ilan)")

    # Listings.json güncel
    if isinstance(data, dict) and "listings" in data:
        data["listings"] = keep
        out = data
    else:
        out = keep
    LISTINGS.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"✓ listings.json güncellendi: {before} → {after}")

    # active_status'tan da temizle (zaten silinen ilanı tekrar check etmeye gerek yok)
    for lid in inactive_ids:
        status.pop(lid, None)
    STATUS.write_text(json.dumps(status, indent=2, ensure_ascii=False))
    print(f"✓ active_status.json temizlendi: kalan {len(status)} kayıt")

    return 0


if __name__ == "__main__":
    sys.exit(main())
