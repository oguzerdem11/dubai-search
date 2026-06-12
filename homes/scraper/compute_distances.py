#!/usr/bin/env python3
"""Bina koordinatlarından mesafe hesaplar:
  • Mazaya BB1 (JLT) — tüm ilanlar için (iş yeri)
  • Dubai Marina merkez — SADECE Marina dışındaki ilanlar için (kullanıcı talebi)

OSRM driving + OSM foot. Cache: data/distances/<lat>_<lng>.json
Kuş uçuşu kullanmaz — sadece kanıtlı gerçek yol.
Idempotent: cache'te eksik kısım varsa sadece onu hesaplar."""
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

_print_lock = threading.Lock()
def _safe_print(msg):
    with _print_lock:
        print(msg, flush=True)

PARSED = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")
CACHE_DIR = Path("/home/borsa/projects/dubai-search/homes/data/distances")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

WORK = (25.0689, 55.1456)       # Mazaya BB1 (JLT)
MARINA = (25.0772, 55.1392)     # Dubai Marina merkez (build_panel.py ile aynı)


def fetch_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 dubai-search/homes"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def osrm_driving(lat, lng, dest):
    url = f"https://router.project-osrm.org/route/v1/driving/{lng},{lat};{dest[1]},{dest[0]}?overview=false"
    d = fetch_json(url)
    r = d["routes"][0]
    return round(r["distance"] / 1000, 2), round(r["duration"] / 60, 1)


def osm_foot(lat, lng, dest):
    url = f"https://routing.openstreetmap.de/routed-foot/route/v1/foot/{lng},{lat};{dest[1]},{dest[0]}?overview=false"
    d = fetch_json(url)
    r = d["routes"][0]
    return round(r["distance"] / 1000, 2), round(r["duration"] / 60)


def cache_key(lat, lng):
    return CACHE_DIR / f"{lat:.5f}_{lng:.5f}.json"


def is_marina(community: str) -> bool:
    return (community or "").strip().lower() == "dubai marina"


def main():
    data = json.loads(PARSED.read_text())
    # Unique koordinatlar — aynı binadaki ilanlar aynı koordinat
    unique = {}
    for l in data["listings"]:
        if not l["must_have_check"]["all_passed"]:
            continue
        c = l.get("coordinates") or {}
        if not c.get("lat") or not c.get("lng"):
            continue
        key = (round(c["lat"], 5), round(c["lng"], 5))
        unique.setdefault(key, {"name": l["building_name"], "community": l["community"], "ids": []})
        unique[key]["ids"].append(l["listing_id"])

    print(f"Unique koordinat: {len(unique)}")

    # 2026-06-12 Oğuz: paralel 5 worker isteği — ThreadPoolExecutor
    MAX_WORKERS = 5
    counters_lock = threading.Lock()
    counters = {"bb1_done": 0, "bb1_cached": 0, "bb1_failed": 0,
                "marina_done": 0, "marina_cached": 0, "marina_failed": 0,
                "marina_skipped_in_marina": 0}

    def process_one(item):
        (lat, lng), info = item
        path = cache_key(lat, lng)
        payload = {}
        if path.exists():
            try:
                payload = json.loads(path.read_text())
            except Exception:
                payload = {}

        need_bb1 = "driving_km" not in payload
        need_marina = not is_marina(info["community"]) and "marina_driving_km" not in payload

        if not need_bb1 and not need_marina:
            with counters_lock:
                counters["bb1_cached"] += 1
                if not is_marina(info["community"]):
                    counters["marina_cached"] += 1
                else:
                    counters["marina_skipped_in_marina"] += 1
            return

        payload.setdefault("lat", lat)
        payload.setdefault("lng", lng)
        payload["building_name"] = info["name"]
        payload["community"] = info["community"]

        if need_bb1:
            try:
                dk, dm = osrm_driving(lat, lng, WORK)
                wk, wm = osm_foot(lat, lng, WORK)
                payload.update({
                    "driving_km": dk, "driving_min": dm,
                    "driving_source": "OSRM router.project-osrm.org",
                    "walking_km": wk, "walking_min": wm,
                    "walking_source": "OSM routing.openstreetmap.de routed-foot",
                })
                _safe_print(f"  ✓ BB1   {info['name'][:28]:28s} drive={dk}km/{dm}dk walk={wk}km/{wm}dk")
                with counters_lock: counters["bb1_done"] += 1
            except Exception as e:
                _safe_print(f"  ✗ BB1   {info['name']}: {type(e).__name__}: {e}")
                with counters_lock: counters["bb1_failed"] += 1
        else:
            with counters_lock: counters["bb1_cached"] += 1

        if is_marina(info["community"]):
            with counters_lock: counters["marina_skipped_in_marina"] += 1
        elif need_marina:
            try:
                mdk, mdm = osrm_driving(lat, lng, MARINA)
                mwk, mwm = osm_foot(lat, lng, MARINA)
                payload.update({
                    "marina_driving_km": mdk, "marina_driving_min": mdm,
                    "marina_driving_source": "OSRM router.project-osrm.org",
                    "marina_walking_km": mwk, "marina_walking_min": mwm,
                    "marina_walking_source": "OSM routing.openstreetmap.de routed-foot",
                })
                _safe_print(f"  ✓ MAR.  {info['name'][:28]:28s} drive={mdk}km/{mdm}dk walk={mwk}km/{mwm}dk")
                with counters_lock: counters["marina_done"] += 1
            except Exception as e:
                _safe_print(f"  ✗ MAR.  {info['name']}: {type(e).__name__}: {e}")
                with counters_lock: counters["marina_failed"] += 1
        else:
            with counters_lock: counters["marina_cached"] += 1

        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False))

    items = sorted(unique.items())
    print(f"Paralel {MAX_WORKERS} worker ile {len(items)} koord işleniyor...")
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futures = [ex.submit(process_one, it) for it in items]
        for i, _ in enumerate(as_completed(futures), 1):
            if i % 50 == 0:
                _safe_print(f"  Progress {i}/{len(items)}")

    print(f"\nBB1   : {counters['bb1_done']} yeni · {counters['bb1_cached']} cached · {counters['bb1_failed']} failed")
    print(f"Marina: {counters['marina_done']} yeni · {counters['marina_cached']} cached · {counters['marina_failed']} failed · {counters['marina_skipped_in_marina']} Marina-içi (atlandı)")


if __name__ == "__main__":
    main()
