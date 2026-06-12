#!/usr/bin/env python3
"""Bina segment delta hesabı + history snapshot.

Akış:
  1. data/research/*.json okur → bugünkü {dosya: segment} haritası
  2. data/segment_history.jsonl son satırını okur → önceki snapshot
  3. Delta hesaplar: yeni bina, kalkan bina, yükselen, düşen, ilk-sınıflanan, geri-dönen, değişmeyen
  4. --dry-run yoksa bugünkü snapshot'ı JSONL'a appender

Çıktı modları:
  default (JSON)       — tam delta, indent=2 (debug + log için)
  --format telegram    — kısa Türkçe mesaj, notify-telegram.sh'a pipe için

Çevre değişkenleri (telegram modunda kullanılır, opsiyonel):
  NEW_LISTINGS    — günün net ilan farkı (örn +101)
  PANEL_URL       — alt satıra eklenir (default: https://borsabeyin.com/dubai-homes/)
"""

import argparse
import glob
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESEARCH_DIR = ROOT / "data" / "research"
HISTORY_FILE = ROOT / "data" / "segment_history.jsonl"

TIER_ORDER = {
    "ELENDI": 0,
    "ZAYIF": 1,
    "ORTA": 2,
    "ORTA-IYI": 3,
    "GUCLU": 4,
    "EN-GUCLU": 5,
}
UNCATEGORIZED = "BILGI-YETERSIZ"

TIER_LABEL = {
    "EN-GUCLU": "EN GÜÇLÜ",
    "GUCLU": "GÜÇLÜ",
    "ORTA-IYI": "ORTA-İYİ",
    "ORTA": "ORTA",
    "ZAYIF": "ZAYIF",
    "ELENDI": "ELENDİ",
    "BILGI-YETERSIZ": "?",
}


def pretty_name(fn: str) -> str:
    return fn.replace(".json", "").replace("__", " / ").replace("-", " ")


def current_snapshot() -> dict:
    snap = {}
    for f in glob.glob(str(RESEARCH_DIR / "*.json")):
        try:
            with open(f) as fp:
                d = json.load(fp)
        except Exception:
            continue
        seg = (d.get("auto_segment") or {}).get("segment") or UNCATEGORIZED
        snap[os.path.basename(f)] = seg
    return snap


def read_last_snapshot():
    if not HISTORY_FILE.exists():
        return None, None
    last = None
    with open(HISTORY_FILE) as f:
        for line in f:
            line = line.strip()
            if line:
                last = line
    if not last:
        return None, None
    try:
        d = json.loads(last)
        return d.get("timestamp"), d.get("snapshot") or {}
    except Exception:
        return None, None


def compute_diff(before: dict, after: dict) -> dict:
    before_keys = set(before.keys())
    after_keys = set(after.keys())

    new_keys = sorted(after_keys - before_keys)
    removed_keys = sorted(before_keys - after_keys)
    common = before_keys & after_keys

    upgrades, downgrades, categorized, uncategorized = [], [], [], []
    unchanged = 0

    for k in common:
        b, a = before[k], after[k]
        if b == a:
            unchanged += 1
            continue
        item = {"name": pretty_name(k), "from": b, "to": a}
        if b == UNCATEGORIZED and a != UNCATEGORIZED:
            categorized.append(item)
        elif a == UNCATEGORIZED and b != UNCATEGORIZED:
            uncategorized.append(item)
        elif b in TIER_ORDER and a in TIER_ORDER:
            if TIER_ORDER[a] > TIER_ORDER[b]:
                upgrades.append(item)
            else:
                downgrades.append(item)
        else:
            # Edge case: unknown segment value
            categorized.append(item)

    new_buildings = [
        {"name": pretty_name(k), "segment": after[k]} for k in new_keys
    ]
    removed_buildings = [
        {"name": pretty_name(k), "segment": before[k]} for k in removed_keys
    ]
    distribution = dict(Counter(after.values()))

    return {
        "new_buildings": new_buildings,
        "removed_buildings": removed_buildings,
        "upgrades": upgrades,
        "downgrades": downgrades,
        "categorized": categorized,
        "uncategorized": uncategorized,
        "unchanged_count": unchanged,
        "distribution": distribution,
        "total_before": len(before),
        "total_after": len(after),
    }


def format_distribution(dist: dict) -> str:
    order = ["EN-GUCLU", "GUCLU", "ORTA-IYI", "ORTA", "ZAYIF", "ELENDI", "BILGI-YETERSIZ"]
    short = {
        "EN-GUCLU": "EN-G",
        "GUCLU": "G",
        "ORTA-IYI": "OI",
        "ORTA": "O",
        "ZAYIF": "Z",
        "ELENDI": "EL",
        "BILGI-YETERSIZ": "?",
    }
    parts = []
    for k in order:
        v = dist.get(k, 0)
        if v:
            parts.append(f"{v} {short[k]}")
    return " · ".join(parts)


def format_new_buildings(news: list) -> list:
    """Group new buildings by segment, return list of lines."""
    by_seg = {}
    for item in news:
        by_seg.setdefault(item["segment"], []).append(item["name"])
    lines = []
    for seg in ["EN-GUCLU", "GUCLU", "ORTA-IYI", "ORTA", "ZAYIF", "ELENDI", "BILGI-YETERSIZ"]:
        names = by_seg.get(seg, [])
        if not names:
            continue
        label = TIER_LABEL[seg]
        if len(names) <= 3:
            lines.append(f"  {label}: {', '.join(names)}")
        else:
            preview = ", ".join(names[:3])
            lines.append(f"  {label}: {preview} (+{len(names) - 3})")
    return lines


def format_telegram(diff: dict, bootstrap: bool = False) -> str:
    now = datetime.now().strftime("%d %b %H:%M")
    new_listings_env = os.environ.get("NEW_LISTINGS", "?")
    panel_url = os.environ.get("PANEL_URL", "https://borsabeyin.com/dubai-homes/")

    if bootstrap:
        dist_line = format_distribution(diff["distribution"])
        return (
            f"🏠 *Dubai Home* günlük tamam — {now}\n"
            f"\n"
            f"📊 İlan: +{new_listings_env} · Bina (toplam): {diff['total_after']}\n"
            f"\n"
            f"ℹ️ Segment geçmişi BUGÜN baseline olarak kaydedildi. "
            f"Yarınki çalışma değişimleri (yükselen/düşen/yeni/kalkan) tam raporlayacak.\n"
            f"\n"
            f"📦 Dağılım: {dist_line}\n"
            f"Panel: {panel_url}"
        )

    new_b = diff["new_buildings"]
    rem_b = diff["removed_buildings"]
    ups = diff["upgrades"]
    downs = diff["downgrades"]
    cats = diff["categorized"]
    uncats = diff["uncategorized"]

    bina_delta = diff["total_after"] - diff["total_before"]

    head = (
        f"🏠 *Dubai Home* günlük tamam — {now}\n"
        f"\n"
        f"📊 İlan: +{new_listings_env} yeni · Bina: {bina_delta:+d} ({diff['total_before']} → {diff['total_after']})\n"
    )

    # Summary counts (always shown — 0 da değerli bilgi)
    summary = (
        f"\n"
        f"⬆️ Yükselen: *{len(ups)}*    ⬇️ Düşen: *{len(downs)}*\n"
        f"🆕 İlk sınıflanan: *{len(cats)}*    ❓ Bilgi-yetersize dönen: *{len(uncats)}*\n"
        f"➕ Yeni bina: *{len(new_b)}*    ➖ Kalkan bina: *{len(rem_b)}*\n"
    )

    sections = []

    def list_section(title: str, items: list, fmt):
        if not items:
            return
        lines = [title]
        for it in items[:8]:
            lines.append(fmt(it))
        if len(items) > 8:
            lines.append(f"  …ve {len(items) - 8} bina daha")
        sections.append("\n".join(lines))

    list_section(
        "⬆️ YÜKSELEN MEVCUT BİNALAR:",
        ups,
        lambda i: f"  {i['name']} ({TIER_LABEL[i['from']]} → {TIER_LABEL[i['to']]})",
    )
    list_section(
        "⬇️ DÜŞEN MEVCUT BİNALAR:",
        downs,
        lambda i: f"  {i['name']} ({TIER_LABEL[i['from']]} → {TIER_LABEL[i['to']]})",
    )
    list_section(
        "🆕 İLK KEZ SINIFLANAN:",
        cats,
        lambda i: f"  {i['name']} → {TIER_LABEL[i['to']]}",
    )
    list_section(
        "❓ BİLGİ-YETERSİZE DÖNEN:",
        uncats,
        lambda i: f"  {i['name']} ({TIER_LABEL[i['from']]} → ?)",
    )

    if new_b:
        sections.append("➕ YENİ BİNALAR:\n" + "\n".join(format_new_buildings(new_b)))
    if rem_b:
        rem_lines = ["➖ KALKAN BİNALAR:"]
        for it in rem_b[:8]:
            rem_lines.append(f"  {it['name']} ({TIER_LABEL.get(it['segment'], it['segment'])})")
        if len(rem_b) > 8:
            rem_lines.append(f"  …ve {len(rem_b) - 8} bina daha")
        sections.append("\n".join(rem_lines))

    body = "\n\n".join(sections)
    if body:
        body = "\n" + body + "\n"

    foot = (
        f"\n📦 Dağılım: {format_distribution(diff['distribution'])}\n"
        f"Panel: {panel_url}"
    )

    return head + summary + body + foot


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="snapshot'ı yazma")
    ap.add_argument("--format", choices=["json", "telegram"], default="json")
    args = ap.parse_args()

    now_iso = datetime.now(timezone.utc).isoformat()
    after = current_snapshot()
    prev_ts, before = read_last_snapshot()

    bootstrap = before is None
    if bootstrap:
        diff = {
            "new_buildings": [],
            "removed_buildings": [],
            "upgrades": [],
            "downgrades": [],
            "categorized": [],
            "uncategorized": [],
            "unchanged_count": 0,
            "distribution": dict(Counter(after.values())),
            "total_before": 0,
            "total_after": len(after),
        }
    else:
        diff = compute_diff(before, after)

    result = {
        "previous_timestamp": prev_ts,
        "current_timestamp": now_iso,
        "bootstrap": bootstrap,
        **diff,
    }

    if not args.dry_run:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        entry = {"timestamp": now_iso, "snapshot": after}
        with open(HISTORY_FILE, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    if args.format == "telegram":
        print(format_telegram(diff, bootstrap=bootstrap))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
