#!/usr/bin/env python3
"""Full scrape: paginate search → collect URLs → fetch all detail pages.
Stdlib only (urllib + ThreadPoolExecutor). Resume-friendly (skips existing).
"""
import re
import sys
import time
import random
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
BASE = "https://www.propertyfinder.ae"
# Değişiklikler (2026-06-09):
#   - pt: 90000 → 160000 (yıllık tavan AED)
#   - monthly versiyonlar eklendi: rp=m, pt=15000
#   - am[]=PA kaldırıldı
# 2026-06-11: Hedef bölge revize. ÇIKARILDI: business-bay, downtown, palm-jumeirah (uzak). EKLENDİ: jvc (Jumeirah Village Circle, id=73, Oğuz teyit etti).
LOCATIONS = [
    ("marina",        50),
    ("jbr",           67),
    ("bluewaters",    9042),
    ("jlt",           71),
    ("city-walk",     15216),
    ("jvc",           73),
]
SEARCH_URLS = []
for label, lid in LOCATIONS:
    SEARCH_URLS.append((
        f"{label}-yearly",
        f"https://www.propertyfinder.ae/en/search?l={lid}&c=2&bdr[]=1&bdr[]=2&pt=160000&fu=0&rp=y&ob=pd",
    ))
    SEARCH_URLS.append((
        f"{label}-monthly",
        f"https://www.propertyfinder.ae/en/search?l={lid}&c=2&bdr[]=1&bdr[]=2&pt=15000&fu=0&rp=m&ob=pd",
    ))

RAW_DIR = Path("/home/borsa/projects/dubai-search/homes/data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)
SEARCH_CACHE = Path("/home/borsa/projects/dubai-search/homes/data/search_pages")
SEARCH_CACHE.mkdir(parents=True, exist_ok=True)
LOG_FILE = Path("/home/borsa/projects/dubai-search/homes/logs") / f"scrape_{datetime.now():%Y%m%d_%H%M%S}.log"
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

MAX_WORKERS = 6
SEARCH_DELAY = (1.5, 3.0)  # sec random between search pages
DETAIL_DELAY = (0.3, 1.0)  # sec random per thread before fetch
MAX_PAGES = 25  # safety cap


def log(msg):
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a") as f:
        f.write(line + "\n")


def fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def collect_listing_urls() -> set:
    """3 bölge için ayrı paginate, birleşik URL set döndür."""
    all_urls = set()
    for label, search_url in SEARCH_URLS:
        log(f"\n  Searching {label.upper()}: {search_url}")
        urls = set()
        prev_count = 0
        stable_pages = 0
        for page in range(1, MAX_PAGES + 1):
            sep = "&" if "?" in search_url else "?"
            url = search_url + f"{sep}page={page}"
            cache_path = SEARCH_CACHE / f"{label}_page_{page:03d}.html"
            try:
                html = fetch(url)
                cache_path.write_text(html)
            except Exception as e:
                log(f"  ✗ {label} page {page} fetch failed: {e}")
                break

            page_urls = set(re.findall(r'/en/plp/rent/[a-zA-Z0-9_-]+\.html', html))
            new_urls = page_urls - urls
            urls.update(page_urls)
            log(f"  {label} p{page:>2}: {len(page_urls):>3} URLs ({len(new_urls):>3} new) → {label} total {len(urls)}")

            if len(urls) == prev_count:
                stable_pages += 1
                if stable_pages >= 2:
                    log(f"  → {label}: no new URLs for 2 pages, stopping")
                    break
            else:
                stable_pages = 0
            prev_count = len(urls)

            time.sleep(random.uniform(*SEARCH_DELAY))
        log(f"  {label.upper()} done: {len(urls)} URLs")
        all_urls.update(urls)
    return all_urls


def fetch_one_detail(rel_url: str) -> tuple[str, bool, str]:
    """Fetch a single detail page, save to RAW_DIR. Returns (lid, success, error)."""
    m = re.search(r'-(\d+)\.html$', rel_url)
    if not m:
        return ("?", False, "no-id-in-url")
    lid = m.group(1)
    out_path = RAW_DIR / f"listing_{lid}.html"
    if out_path.exists() and out_path.stat().st_size > 10000:
        return (lid, True, "cached")

    time.sleep(random.uniform(*DETAIL_DELAY))
    try:
        html = fetch(BASE + rel_url)
        if len(html) < 5000:
            return (lid, False, f"too-short ({len(html)} B)")
        out_path.write_text(html)
        return (lid, True, "fetched")
    except urllib.error.HTTPError as e:
        return (lid, False, f"http {e.code}")
    except Exception as e:
        return (lid, False, f"err {type(e).__name__}: {e}")


def main():
    log(f"=== Full scrape start: {datetime.now():%Y-%m-%d %H:%M:%S} ===")
    log(f"Search areas: {', '.join(label for label, _ in SEARCH_URLS)}")
    log(f"Workers: {MAX_WORKERS}")

    # Step 1: collect detail URLs
    log("\n[1/2] Collecting detail URLs from search...")
    rel_urls = collect_listing_urls()
    if not rel_urls:
        log("✗ No URLs collected. Aborting.")
        sys.exit(1)
    log(f"\n✓ Collected {len(rel_urls)} unique detail URLs")

    # Step 2: fetch details in parallel
    log(f"\n[2/2] Fetching detail pages ({len(rel_urls)} total)...")
    fetched, cached, failed = 0, 0, 0
    failures = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futures = {ex.submit(fetch_one_detail, u): u for u in rel_urls}
        for i, fut in enumerate(as_completed(futures), 1):
            lid, ok, info = fut.result()
            if ok:
                if info == "cached":
                    cached += 1
                else:
                    fetched += 1
            else:
                failed += 1
                failures.append((lid, info))
            if i % 25 == 0 or i == len(futures):
                log(f"  Progress {i:>3}/{len(futures)} | fetched={fetched} cached={cached} failed={failed}")

    log(f"\n=== Done: {datetime.now():%H:%M:%S} ===")
    log(f"  Fetched: {fetched} | Cached (skipped): {cached} | Failed: {failed}")
    if failures:
        log(f"\nFailures ({len(failures)}):")
        for lid, err in failures[:20]:
            log(f"  {lid}: {err}")
        if len(failures) > 20:
            log(f"  ... +{len(failures)-20} more")


if __name__ == "__main__":
    main()
