#!/usr/bin/env python3
"""Bayut.com'dan kira ilanları topla — captcha-cookie tabanlı bypass.

İŞ AKIŞI:
1. Kullanıcı kendi tarayıcısında bayut.com'a gider, çıkan Captcha'yı manuel çözer
2. Browser'da DevTools → Application → Cookies → bayut.com cookies → JSON export
   VEYA "Cookie Editor" extension ile "Export → Netscape/JSON" → tek dosya
3. Cookie dosyasını sunucuya at: scp bayut_cookies.json borsa@borsa-vps:~/projects/dubai-search/homes/data/bayut_cookies.json
4. Bu script `python3 scraper/bayut_scrape.py` ile çalışır
5. Bayut'tan 8 bölge × 2 dönem (yearly + monthly) × N sayfa listing toplar
6. Her ilanı parse eder → listings.json'a entegre (lid prefix: by-XXX)

COOKIE TAZE TUTMA: Bayut cookie'leri ~24h geçerli. Süresi dolunca script
'cookie geçersiz' der → user yeniden çözer.

PF mantığıyla aynı filtreler:
- 8 bölge: marina, jbr, bluewaters, jlt, business-bay, downtown, city-walk, palm-jumeirah
- 2 dönem: yearly (max 160k AED), monthly (max 15k AED)
- 1-2 BR
"""

import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("ERROR: playwright kurulu değil — pip install playwright (venv'de)")
    sys.exit(1)

try:
    from playwright_stealth import Stealth
    HAS_STEALTH = True
except ImportError:
    HAS_STEALTH = False

ROOT = Path("/home/borsa/projects/dubai-search/homes")
COOKIES_FILE = ROOT / "data" / "bayut_cookies.json"
OUT_RAW = ROOT / "data" / "bayut_raw"
OUT_LISTINGS = ROOT / "data" / "bayut_listings.json"
OUT_RAW.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# Bayut community slug'ları (manuel doğrulama gerek — bayut.com/to-rent/apartments/dubai/<slug>/)
LOCATIONS = [
    "dubai-marina",
    "jumeirah-beach-residence-jbr",
    "bluewaters",
    "jumeirah-lake-towers-jlt",
    "business-bay",
    "downtown-dubai",
    "city-walk",
    "palm-jumeirah",
]

# Bayut URL parametreleri (PF'nin pt=160000, bdr[]=1, bdr[]=2 dengi)
def build_search_url(slug: str, period: str, page: int = 1) -> str:
    if period == "yearly":
        return f"https://www.bayut.com/to-rent/apartments/dubai/{slug}/?price_max=160000&beds_in=1%2C2&rent_frequency=yearly&page={page}"
    else:
        return f"https://www.bayut.com/to-rent/apartments/dubai/{slug}/?price_max=15000&beds_in=1%2C2&rent_frequency=monthly&page={page}"


def load_cookies() -> list[dict]:
    """Cookie dosyasını yükle. Hem JSON array (Cookie Editor) hem Netscape format destekler."""
    if not COOKIES_FILE.exists():
        print(f"❌ COOKIE DOSYASI YOK: {COOKIES_FILE}")
        print()
        print("YAPILACAKLAR:")
        print("  1. Tarayıcıda https://www.bayut.com/ aç, Captcha'yı manuel çöz")
        print("  2. DevTools → Application → Cookies → bayut.com cookies'i seç")
        print("  3. Chrome extension 'Cookie Editor' veya 'EditThisCookie' kullan, JSON export")
        print(f"  4. JSON dosyasını sunucuya at: scp bayut_cookies.json borsa@borsa-vps:{COOKIES_FILE}")
        print("  5. Tekrar çalıştır: python3 scraper/bayut_scrape.py")
        sys.exit(1)

    with open(COOKIES_FILE, encoding="utf-8") as f:
        data = json.load(f)

    # Cookie Editor format → Playwright format
    cookies = []
    if isinstance(data, dict) and "cookies" in data:
        data = data["cookies"]
    for c in data:
        ck = {
            "name": c.get("name"),
            "value": c.get("value"),
            "domain": c.get("domain") or ".bayut.com",
            "path": c.get("path") or "/",
        }
        # sameSite ve secure
        if "sameSite" in c:
            ss = str(c["sameSite"]).lower()
            ck["sameSite"] = {"strict": "Strict", "lax": "Lax", "no_restriction": "None", "none": "None"}.get(ss, "Lax")
        if "secure" in c:
            ck["secure"] = bool(c["secure"])
        if "httpOnly" in c:
            ck["httpOnly"] = bool(c["httpOnly"])
        if "expirationDate" in c:
            ck["expires"] = int(c["expirationDate"])
        elif "expires" in c and isinstance(c["expires"], (int, float)):
            ck["expires"] = int(c["expires"])
        if ck["name"] and ck["value"]:
            cookies.append(ck)
    print(f"✓ {len(cookies)} cookie yüklendi")
    return cookies


async def scrape_search_page(page, url: str) -> list[dict]:
    """Search results sayfasından listing kart linklerini topla."""
    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(3000)
    title = await page.title()
    if "captcha" in title.lower() or "verify" in title.lower():
        return None  # cookie geçersiz
    # Bayut search'te listing kartları için __NEXT_DATA__ veya HTML scrape
    html = await page.content()
    # Listing URL pattern: /property/details-<id>.html
    links = set(re.findall(r'href="(/property/details-[a-zA-Z0-9_-]+\.html)"', html))
    return [f"https://www.bayut.com{l}" for l in links]


async def scrape_listing_detail(page, url: str) -> dict | None:
    """Tek ilan detayını çek, parse et."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2000)
        html = await page.content()
        title = await page.title()
        if "captcha" in title.lower() or len(html) < 5000:
            return None
        # __NEXT_DATA__ parse
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if not m:
            return None
        data = json.loads(m.group(1))
        props = data.get("props", {}).get("pageProps", {})
        prop = props.get("property") or {}
        if not prop:
            return None

        lid = "by-" + str(prop.get("externalID") or prop.get("id") or "")
        if lid == "by-":
            return None

        return {
            "listing_id": lid,
            "source": "bayut",
            "listing_url": url,
            "building_name": prop.get("title") or prop.get("name") or "",
            "community": (prop.get("location") or [{}])[-1].get("name") if prop.get("location") else "",
            "price_aed_yearly": prop.get("price") if prop.get("rentFrequency") == "yearly" else (prop.get("price") or 0) * 12,
            "price_aed_monthly": prop.get("price") if prop.get("rentFrequency") == "monthly" else round((prop.get("price") or 0) / 12, 2),
            "price_period": prop.get("rentFrequency") or "yearly",
            "size_sqft": (prop.get("area") or 0),
            "size_m2": round((prop.get("area") or 0) * 0.092903, 2),
            "bedrooms": prop.get("rooms") or 0,
            "bathrooms": prop.get("baths") or 0,
            "furnishing": "furnished" if prop.get("furnishingStatus") == "furnished" else "unfurnished",
            "coordinates": {"lat": prop.get("geography", {}).get("lat"), "lng": prop.get("geography", {}).get("lng")},
            "images": [img.get("url") for img in (prop.get("photos") or []) if isinstance(img, dict) and img.get("url")][:10],
            "description_full": prop.get("description") or "",
            "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    except Exception as e:
        print(f"  detail err {url}: {e}")
        return None


async def main():
    cookies = load_cookies()

    async with (Stealth().use_async(async_playwright()) if HAS_STEALTH else async_playwright()) as p:
        browser = await p.chromium.launch(
            headless=False,  # XVFB lazım
            args=['--no-sandbox', '--disable-blink-features=AutomationControlled', '--disable-dev-shm-usage'],
        )
        ctx = await browser.new_context(
            user_agent=UA,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
            timezone_id="Asia/Dubai",
        )
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()

        # 1) Search URL'lerinden listing linklerini topla
        all_urls: set[str] = set()
        for slug in LOCATIONS:
            for period in ["yearly", "monthly"]:
                for pg in range(1, 4):  # ilk 3 sayfa (her sayfa ~25 ilan)
                    url = build_search_url(slug, period, pg)
                    print(f"  {slug}/{period}/page{pg}...")
                    urls = await scrape_search_page(page, url)
                    if urls is None:
                        print(f"❌ Cookie geçersiz / Captcha tekrar geldi. Yeniden çöz + cookie güncelle.")
                        await browser.close()
                        return
                    all_urls.update(urls)
                    print(f"    +{len(urls)} link (toplam {len(all_urls)})")
                    if len(urls) == 0:
                        break  # bu bölgenin sayfa sınırı bitti

        print(f"\nToplam {len(all_urls)} unique ilan linki bulundu.")
        print("Detay sayfaları çekiliyor...")

        # 2) Her ilan detayını çek
        listings = []
        for i, url in enumerate(sorted(all_urls), 1):
            print(f"  [{i}/{len(all_urls)}] {url[-50:]}")
            detail = await scrape_listing_detail(page, url)
            if detail:
                listings.append(detail)
                # Tek tek kaydet (resume için)
                if i % 25 == 0:
                    OUT_LISTINGS.write_text(json.dumps({"listings": listings, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=2, ensure_ascii=False))

        OUT_LISTINGS.write_text(json.dumps({"listings": listings, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=2, ensure_ascii=False))
        print(f"\n✓ {len(listings)} ilan kaydedildi: {OUT_LISTINGS}")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
