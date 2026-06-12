#!/usr/bin/env python3
"""İlan aktif mi? — her parsed listing'in listing_url'ine HEAD request at, 404/410 → kalktı.

Çıktı: data/active_status.json
  {
    "<lid>": {"active": true|false, "status_code": 200|404|null, "last_check": "ISO", "url": "..."},
    ...
  }

Stratejı:
- HEAD request, no body
- 200/2xx → aktif
- 404/410 → kalktı (inactive)
- 403/5xx/timeout → "belirsiz" — eski karar korunur (false-positive yok)
- Concurrent: ThreadPoolExecutor (16 worker)

Sonra build_panel.py inaktifleri "📕 Yayından kalktı" banner ile gösterir veya tamamen atlar.
"""

import json
import sys
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/borsa/projects/dubai-search/homes")
LISTINGS_FILE = ROOT / "data" / "parsed" / "listings.json"
STATUS_FILE = ROOT / "data" / "active_status.json"

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
TIMEOUT = 15
MAX_WORKERS = 16

# Bu kodlar → kesin kalktı (PF tarafı "yok" diyor)
GONE_CODES = {404, 410}
# Bu kodlar → kesin aktif
OK_CODES = {200, 201, 202, 203, 204}
# Bu kodlar → belirsiz, eski karar korunur
UNCERTAIN_CODES = {403, 429, 500, 502, 503, 504}


def head_request(url: str) -> int | None:
    """HEAD request, status code döndürür. Hata olursa None."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError, ConnectionResetError, OSError):
        return None


def check_listing(item: tuple[str, str]) -> tuple[str, str, int | None]:
    lid, url = item
    if not url:
        return (lid, url, None)
    code = head_request(url)
    # 403 → GET ile bir kez daha dene (bot wall bazen HEAD'i bloke ediyor)
    if code == 403:
        try:
            req = urllib.request.Request(url, method="GET", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                code = resp.status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception:
            pass
    return (lid, url, code)


def load_existing_status() -> dict:
    if STATUS_FILE.exists():
        try:
            with open(STATUS_FILE, encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {}
    return {}


def save_status(status: dict) -> None:
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2, ensure_ascii=False)
    tmp.replace(STATUS_FILE)


def main():
    with open(LISTINGS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    listings = data.get("listings", data) if isinstance(data, dict) else data
    print(f"Kontrol edilecek ilan: {len(listings)}")

    existing = load_existing_status()
    items = [(l["listing_id"], l.get("listing_url") or "") for l in listings if l.get("listing_url")]
    print(f"Geçerli URL'li: {len(items)}")

    status = dict(existing)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stats = {"checked": 0, "ok": 0, "gone": 0, "uncertain": 0, "no_url": 0}

    # No URL → tek başına aktif olarak işaretle (Dubizzle vb. import edilenler)
    for l in listings:
        if not l.get("listing_url"):
            lid = l["listing_id"]
            status[lid] = {
                "active": True,
                "status_code": None,
                "last_check": now_iso,
                "url": "",
                "reason": "no_url_skipped",
            }
            stats["no_url"] += 1

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = {ex.submit(check_listing, it): it for it in items}
        for i, fut in enumerate(as_completed(futs), 1):
            lid, url, code = fut.result()
            prev = existing.get(lid, {})
            if code in OK_CODES:
                active = True
                stats["ok"] += 1
                reason = "http_ok"
            elif code in GONE_CODES:
                active = False
                stats["gone"] += 1
                reason = f"http_{code}"
            else:
                # Belirsiz — eski kararı koru, yoksa varsayılan aktif
                active = prev.get("active", True)
                stats["uncertain"] += 1
                reason = f"uncertain_http_{code}"
            status[lid] = {
                "active": active,
                "status_code": code,
                "last_check": now_iso,
                "url": url,
                "reason": reason,
            }
            stats["checked"] += 1
            if i % 250 == 0:
                el = time.time() - t0
                rate = i / el if el > 0 else 0
                eta = (len(items) - i) / rate if rate > 0 else 0
                print(f"  {i}/{len(items)} · ok={stats['ok']} gone={stats['gone']} unc={stats['uncertain']} · {rate:.1f}/sn · ETA {eta:.0f}sn")
                save_status(status)  # periyodik kaydet

    save_status(status)
    print()
    print(f"✓ Bitti. Toplam {stats['checked']} kontrol, {stats['ok']} aktif, {stats['gone']} KALKTI, {stats['uncertain']} belirsiz, {stats['no_url']} url'siz")
    print(f"  Süre: {time.time() - t0:.0f}sn")
    print(f"  Kayıt: {STATUS_FILE}")


if __name__ == "__main__":
    main()
