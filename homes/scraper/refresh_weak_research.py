#!/usr/bin/env python3
"""Zayıf research dosyalarını arşivle (auto_research --retry sonrasında yeniden işlensin).

Zayıf kriterleri (HERHANGİ BİRİ true ise zayıf):
1. Toplam unique evidence URL sayısı < 3 (generic text "DuckDuckGo Web Search" sayılmaz, sadece http*:// URL'ler)
2. developer + year_completed ikisi de boş veya "DenedimAmaYok"
3. scores objesinde 6 dimension'ın 3'ünden fazlasında evidence=[]
4. recommendation alanı 200 karakterden az veya boş

Davranış:
- Zayıf dosyalar `_archive/<timestamp>-weak/` altına taşınır (silinmez!)
- Sonra auto_research --retry çalıştırıldığında bu binalar "missing" sayılır ve yeniden işlenir
- Önemli: build_panel.py rebuild'ten ÖNCE auto_research bitsin (panel "?/50" gösterir kısa süre)

Kullanım:
  python3 scraper/refresh_weak_research.py            # arşivle + sayıları yazdır
  python3 scraper/refresh_weak_research.py --dry-run  # sadece sayıları yazdır, arşivleme yok
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path("/home/borsa/projects/dubai-search/homes")
RESEARCH_DIR = ROOT / "data" / "research"


def is_weak(r: dict) -> tuple[bool, str]:
    """(zayıf_mi, sebep) döndür"""
    # 1. Evidence URL sayısı
    urls = set()
    for dim_name, dim_data in (r.get("scores") or {}).items():
        for ev in (dim_data.get("evidence") or []):
            src = ev.get("source", "")
            if src.startswith("http"):
                urls.add(src)
    if len(urls) < 3:
        return True, f"sadece {len(urls)} unique URL evidence"

    # 2. Developer + year ikisi de yok
    dev = r.get("developer") or r.get("developer_year") or ""
    yr = r.get("year_completed") or ""
    if (not dev or dev == "DenedimAmaYok") and (not yr or yr == "DenedimAmaYok"):
        return True, "developer + year ikisi de yok"

    # 3. 3+ dimension'da evidence boş
    empty_dims = 0
    for dim_name in ("parking", "pets", "smell_pest", "courier", "liveliness", "demographics"):
        ev = ((r.get("scores") or {}).get(dim_name) or {}).get("evidence") or []
        if not ev:
            empty_dims += 1
    if empty_dims >= 3:
        return True, f"{empty_dims} dimension evidence boş"

    # 4. Recommendation çok kısa
    rec = r.get("recommendation") or ""
    if len(rec) < 200:
        return True, f"recommendation {len(rec)} char (kısa)"

    return False, ""


def main():
    dry_run = "--dry-run" in sys.argv

    files = list(RESEARCH_DIR.glob("*.json"))
    print(f"📂 Tarama: {len(files)} research dosyası")

    archive_dir = RESEARCH_DIR / "_archive" / f"{datetime.now():%Y%m%d-%H%M%S}-weak-refresh"

    weak = []
    strong = 0
    for p in files:
        try:
            r = json.loads(p.read_text())
        except Exception:
            continue
        is_w, reason = is_weak(r)
        if is_w:
            weak.append((p, reason))
        else:
            strong += 1

    print(f"\n📊 SONUÇ:")
    print(f"  Sağlam research: {strong} ({strong*100//max(1,len(files))}%)")
    print(f"  Zayıf research: {len(weak)} ({len(weak)*100//max(1,len(files))}%)")

    # Sebep dağılımı
    reasons = {}
    for _, r in weak:
        key = r.split("(")[0].strip()
        reasons[key] = reasons.get(key, 0) + 1
    print(f"\n  Zayıflık sebepleri:")
    for k, v in sorted(reasons.items(), key=lambda x: -x[1]):
        print(f"    {v:4d}  {k}")

    if dry_run:
        print("\n⏸ --dry-run: arşivleme yok")
        if weak[:5]:
            print("\n  Sample zayıf:")
            for p, r in weak[:5]:
                print(f"    - {p.name}  →  {r}")
        return

    if not weak:
        print("\n✓ Tüm research sağlam, arşivleme gereksiz")
        return

    archive_dir.mkdir(parents=True, exist_ok=True)
    moved = 0
    for p, _ in weak:
        try:
            shutil.move(str(p), str(archive_dir / p.name))
            moved += 1
        except Exception as e:
            print(f"  ⚠️ {p.name}: {e}")

    print(f"\n📦 Arşivlendi: {moved} dosya → {archive_dir}")
    print(f"\nSonraki adım: auto_research.py --retry → bu binalar 'eksik' sayılıp yeniden işlenecek")


if __name__ == "__main__":
    main()
