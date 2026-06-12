#!/usr/bin/env python3
"""Per-building research: Brave Search + Bayut + PropertyFinder + FlatReviews.
Saves raw snippets to data/research/{community}_{slug}.json.
Strict: every datum carries source URL + raw text (no fabrication).
"""
import json
import re
import time
import random
import urllib.request
import urllib.parse
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html import unescape
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9",
    "Accept-Language": "en-US,en;q=0.9",
}

RES_DIR = Path("/home/borsa/projects/dubai-search/homes/data/research")
RES_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = Path("/home/borsa/projects/dubai-search/homes/logs") / f"research_{datetime.now():%Y%m%d_%H%M%S}.log"


def log(msg):
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a") as f:
        f.write(line + "\n")


def fetch(url: str, timeout: int = 25):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, f"ERR:{type(e).__name__}:{e}"


def slugify(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[^a-z0-9\s-]", "", s)
    s = re.sub(r"\s+", "-", s).strip("-")
    return s


# ───── Brave Search parser ─────
def brave_search(query: str, max_results: int = 15):
    url = "https://search.brave.com/search?" + urllib.parse.urlencode({"q": query, "source": "web"})
    code, html = fetch(url)
    if code != 200 or not html:
        return []
    blocks = re.split(r'<div[^>]*class="result-wrapper[^"]*"', html)[1:]
    results = []
    for block in blocks[:max_results]:
        end = block.find("</article>")
        if end < 0:
            end = min(len(block), 6000)
        chunk = block[:end]
        title_m = re.search(r'class="[^"]*(?:search-snippet-title|title)[^"]*"[^>]*>(.+?)(?:</a>|</h\d)', chunk, re.DOTALL)
        if not title_m:
            continue
        title_text = re.sub(r"<[^>]+>", " ", title_m.group(1))
        title_text = re.sub(r"\s+", " ", title_text).strip()
        url_m = re.search(r'href="(https?://[^"]+)"', chunk)
        if not url_m:
            continue
        snippet = ""
        snip_m = re.search(r'class="snippet-description[^"]*"[^>]*>(.+?)</(?:div|p|span)', chunk, re.DOTALL)
        if snip_m:
            snippet = re.sub(r"<[^>]+>", " ", snip_m.group(1))
            snippet = re.sub(r"\s+", " ", snippet).strip()
        results.append({
            "title": unescape(title_text)[:400],
            "url": url_m.group(1),
            "snippet": unescape(snippet)[:600],
        })
    return results


# ───── Bayut building page parser ─────
def fetch_bayut_building(slug: str):
    url = f"https://www.bayut.com/buildings/{slug}/"
    code, html = fetch(url)
    if code != 200 or len(html) < 5000:
        return {"url": url, "status": code, "found": False, "text": ""}
    # Bayut content text: strip script/style, get visible text
    visible = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL)
    visible = re.sub(r"<style[^>]*>.*?</style>", "", visible, flags=re.DOTALL)
    visible = re.sub(r"<[^>]+>", " ", visible)
    visible = re.sub(r"\s+", " ", visible).strip()
    # Keep middle portion (skips nav/footer boilerplate)
    return {"url": url, "status": 200, "found": True, "text": visible[:8000]}


# ───── PropertyFinder building page parser ─────
def fetch_pf_building(community_slug: str, building_slug: str):
    url = f"https://www.propertyfinder.ae/en/rent/dubai/properties-for-rent-{community_slug}-{building_slug}.html"
    code, html = fetch(url)
    if code != 200 or len(html) < 10000:
        return {"url": url, "status": code, "found": False, "text": "", "listing_count": None}
    title_m = re.search(r"<title>([^<]+)</title>", html)
    title = title_m.group(1) if title_m else ""
    count_m = re.search(r"(\d+)\s*Properties for rent", title or html)
    count = int(count_m.group(1)) if count_m else None
    return {"url": url, "status": 200, "found": True, "text": title[:300], "listing_count": count}


# ───── FlatReviews fetch + parse ─────
def fetch_flatreviews(url: str):
    code, html = fetch(url)
    if code != 200 or len(html) < 5000:
        return {"url": url, "status": code, "found": False, "reviews": [], "rating": None}
    rating_m = re.search(r"overall rating of\s*([\d.]+)\s*based on\s*(\d+)\s*reviews", html, re.IGNORECASE)
    rating = {"score": float(rating_m.group(1)), "count": int(rating_m.group(2))} if rating_m else None
    # Strip scripts/styles
    visible = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL)
    visible = re.sub(r"<style[^>]*>.*?</style>", "", visible, flags=re.DOTALL)
    # Look for review-like text blocks: long sentences containing "Moved", "Living", review-y verbs
    blocks = re.findall(r"<(?:p|div|span)[^>]*>(.*?)</(?:p|div|span)>", visible, re.DOTALL)
    reviews = []
    for b in blocks:
        text = re.sub(r"<[^>]+>", " ", b)
        text = re.sub(r"\s+", " ", text).strip()
        if 80 <= len(text) <= 1200:
            # Heuristic: looks like a review
            if any(kw in text.lower() for kw in ["moved", "living", "year", "apartment", "building", "bedroom", "neighbour", "balcony", "view", "noise", "smell", "pest", "ant", "cockroach", "security", "parking", "maintenance"]):
                reviews.append(text)
    # Dedupe + cap
    seen = set()
    uniq = []
    for r in reviews:
        if r in seen:
            continue
        seen.add(r)
        uniq.append(r)
    return {"url": url, "status": 200, "found": True, "rating": rating, "reviews": uniq[:20]}


# ───── Main per-building research ─────
def research_building(building_name: str, community: str) -> dict:
    bslug = slugify(building_name)
    cslug = slugify(community) if community else ""

    # 1) Brave Search — gather snippets + find FlatReviews / Bayut / PF URLs
    queries = [
        f'"{building_name}" {community} review resident living',
        f'"{building_name}" Dubai pest smell ants cockroach complaint',
    ]
    all_snippets = []
    fr_urls = set()
    for q in queries:
        rs = brave_search(q, max_results=12)
        for r in rs:
            r["source_query"] = q
            all_snippets.append(r)
            if "flatreviews.com" in r["url"]:
                fr_urls.add(r["url"])
        time.sleep(random.uniform(1.0, 2.0))

    # 2) FlatReviews direct (if URL found)
    flatreviews = []
    for fr in fr_urls:
        fr_data = fetch_flatreviews(fr)
        flatreviews.append(fr_data)
        time.sleep(random.uniform(0.5, 1.5))

    # 3) Bayut building page
    bayut = fetch_bayut_building(bslug)
    time.sleep(random.uniform(0.5, 1.5))

    # 4) PropertyFinder building page
    pf = fetch_pf_building(cslug, bslug)
    time.sleep(random.uniform(0.5, 1.5))

    return {
        "building_name": building_name,
        "community": community,
        "slug": bslug,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "brave_snippets": all_snippets,
        "flatreviews": flatreviews,
        "bayut": bayut,
        "propertyfinder_building": pf,
    }


def main():
    # Load unique buildings from parsed listings
    listings_path = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")
    data = json.loads(listings_path.read_text())
    passed = [l for l in data["listings"] if l["must_have_check"]["all_passed"]]
    unique = {}
    for l in passed:
        key = (l["community"], l["building_name"])
        unique.setdefault(key, []).append(l)

    log(f"=== Research start: {len(unique)} unique buildings ({len(passed)} listings) ===")

    completed, skipped, failed = 0, 0, 0
    # Sequential per-building (each does multiple HTTP requests internally)
    for i, ((community, name), instances) in enumerate(sorted(unique.items()), 1):
        if not name or not community:
            log(f"  ✗ Skip {i}: missing name or community")
            skipped += 1
            continue
        out_path = RES_DIR / f"{slugify(community)}__{slugify(name)}.json"
        if out_path.exists():
            log(f"  ⊙ Cached {i}/{len(unique)}: {name}")
            skipped += 1
            continue

        log(f"  → [{i:>3}/{len(unique)}] {name}  ({community})  [{len(instances)} ilan]")
        try:
            result = research_building(name, community)
            out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
            n_snip = len(result["brave_snippets"])
            n_fr = sum(len(fr.get("reviews", [])) for fr in result["flatreviews"])
            ba_ok = result["bayut"]["found"]
            pf_ok = result["propertyfinder_building"]["found"]
            log(f"     ✓ Brave:{n_snip} FlatReviews:{n_fr} Bayut:{'✓' if ba_ok else '✗'} PF:{'✓' if pf_ok else '✗'}")
            completed += 1
        except Exception as e:
            log(f"     ✗ Error: {type(e).__name__}: {e}")
            failed += 1
        time.sleep(random.uniform(2.0, 4.0))  # Polite gap between buildings

    log(f"\n=== Done ===")
    log(f"  Completed: {completed} | Cached: {skipped} | Failed: {failed}")


if __name__ == "__main__":
    main()
