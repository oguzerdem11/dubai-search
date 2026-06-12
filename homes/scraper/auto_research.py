#!/usr/bin/env python3
"""Otomatik bina research'i — yeni binalar için PF reviews + WebSearch + Claude CLI ile 6 score üret.

Pipeline:
1. listings.json'dan eleyici geçen unique (community, building_name) listesi
2. Research dosyası yoksa: PF building reviews fetch + DuckDuckGo HTML search
3. Tüm raw data + schema ile Claude CLI'ı çağır → JSON üret
4. data/research/<community-slug>__<building-slug>.json yaz
5. compute_segment.py --apply zincirine bağlanır

Idempotent: research dosyası varsa SKIP.
Model: Opus 4.8 (subscription kullanıcısı — Haiku yasak). Türkçe sentez kalitesi için zorunlu.
"""
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

PROJECT = Path("/home/borsa/projects/dubai-search/homes")
LISTINGS = PROJECT / "data/parsed/listings.json"
RESEARCH_DIR = PROJECT / "data/research"
RAW_RESEARCH = PROJECT / "data/research_raw"
LOG = PROJECT / "logs"
LOG.mkdir(exist_ok=True)
RAW_RESEARCH.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
FETCH_DELAY = 1.0
CLAUDE_MODEL = "claude-opus-4-8"  # OPUS 4.8 ZORUNLU — Haiku ASLA kullanma (user kuralı 2026-06-10)
CLAUDE_TIMEOUT = 300  # 5dk — WebSearch + WebFetch sentez için Opus 4.8 zaman alır
FETCH_TIMEOUT = 12  # sec — DDG bazen hang oluyor


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def community_slug_for_url(community: str) -> str:
    """PF URL pattern için community slug."""
    m = {
        "Dubai Marina": "dubai-marina",
        "Jumeirah Beach Residence": "jumeirah-beach-residence",
        "Jumeirah Lake Towers": "jumeirah-lake-towers",
        "Business Bay": "business-bay",
        "Downtown Dubai": "downtown-dubai",
        "Palm Jumeirah": "palm-jumeirah",
        "City Walk": "city-walk",
        "Al Wasl": "al-wasl",
        "Bluewaters": "bluewaters",
        "Bluewaters Island": "bluewaters-island",
    }
    return m.get(community, slugify(community))


def research_file_path(community: str, building_name: str) -> Path:
    return RESEARCH_DIR / f"{slugify(community)}__{slugify(building_name)}.json"


def fetch_url(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def fetch_pf_building_reviews(community: str, building_name: str) -> dict:
    """PF building reviews sayfasından structured review data.
    Veri kaynağı: __NEXT_DATA__ içinde props.pageProps.locationReviews.data.<lid>.current.reviews
    """
    com_slug = community_slug_for_url(community)
    b_slug = slugify(building_name)
    url = f"https://www.propertyfinder.ae/en/building-reviews/dubai/{com_slug}-{b_slug}.html"
    try:
        html = fetch_url(url)
        if "Page not found" in html or len(html) < 5000:
            return {"url": url, "found": False, "raw": ""}

        # __NEXT_DATA__ → structured reviews
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        rating = None
        review_count = None
        reviews_text = []
        category_breakdown = {}

        if m:
            try:
                nd = json.loads(m.group(1))
                pp = nd.get('props', {}).get('pageProps', {})
                loc_reviews = (pp.get('locationReviews') or {}).get('data', {}) or {}
                # Tüm location-level review'leri topla (community + bina seviyesi)
                for lid, ld in loc_reviews.items():
                    cur = (ld or {}).get('current') or {}
                    revs = cur.get('reviews') or []
                    for r in revs[:20]:
                        body = (r.get('body') or '').strip()
                        if body:
                            reviews_text.append({
                                "rating": r.get('rating'),
                                "title": (r.get('title') or '').strip(),
                                "body": body[:1200],
                                "location": r.get('location_name') or '',
                            })
                    review_count = (review_count or 0) + len(revs)

                # Schema rating (genelde building seviyesinde)
                schema = pp.get('schema') or {}
                if isinstance(schema, dict):
                    r_val = schema.get('rating')
                    if r_val and r_val != 0:
                        rating = r_val

                # Breakdown (overall rating + kategori)
                # PF zaman zaman pageProps.breakdown veya benzeri içerir
                def find_breakdown(obj, depth=0):
                    if depth > 6 or category_breakdown:
                        return
                    if isinstance(obj, dict):
                        for k, v in obj.items():
                            kl = k.lower()
                            if kl in ('breakdown','rating_breakdown','categories','overall_breakdown') and isinstance(v, (dict, list)):
                                if isinstance(v, dict):
                                    for ck, cv in v.items():
                                        if isinstance(cv, (int, float)):
                                            category_breakdown[ck.lower()] = cv
                                elif isinstance(v, list):
                                    for item in v:
                                        if isinstance(item, dict) and 'name' in item and 'value' in item:
                                            category_breakdown[item['name'].lower()] = item['value']
                            else:
                                find_breakdown(v, depth+1)
                    elif isinstance(obj, list):
                        for x in obj[:5]:
                            find_breakdown(x, depth+1)
                find_breakdown(pp)
            except Exception:
                pass

        # JSON-LD fallback rating + reviewCount
        if rating is None or review_count is None:
            for m_ld in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.DOTALL):
                try:
                    ld = json.loads(m_ld.group(1))
                    items = ld if isinstance(ld, list) else [ld]
                    for item in items:
                        if not isinstance(item, dict): continue
                        ag = item.get("aggregateRating") or {}
                        if rating is None and ag.get("ratingValue"):
                            rating = ag["ratingValue"]
                        if review_count is None and ag.get("reviewCount"):
                            review_count = ag["reviewCount"]
                except Exception:
                    continue

        # Yorumları text olarak birleştir
        text_parts = []
        for r in reviews_text[:15]:
            prefix = f"[{r['rating']}/5]" if r.get('rating') else ""
            loc = f" ({r['location']})" if r.get('location') else ""
            text_parts.append(f"{prefix}{loc} {r['title']}: {r['body']}")
        full_text = "\n\n".join(text_parts)

        return {
            "url": url,
            "found": True,
            "rating": rating,
            "review_count": review_count,
            "category_breakdown": category_breakdown,
            "reviews_text": full_text[:7000],
            "review_objects": reviews_text[:15],
        }
    except Exception as e:
        return {"url": url, "found": False, "error": str(e)}


def fetch_web_search(building_name: str, community: str) -> dict:
    """DuckDuckGo HTML search — bina hakkında bağımsız yorumlar.
    Çoklu sorgu: Reddit, expat forum, YouTube comments, smell/pest/management/maintenance.
    Her sorgudan en fazla 6 snippet, toplam 25 ile sınırlı. DDG bot detection için kısa timeout + sleep."""
    queries = [
        f'"{building_name}" {community} review smell pest cockroach mold',
        f'"{building_name}" reddit dubai apartment review',
        f'"{building_name}" dubai expat forum review',
        f'"{building_name}" "site:youtube.com" tour review',
        f'"{building_name}" {community} maintenance management complaint',
        f'"{building_name}" dubai living tenant review pros cons',
        f'"{building_name}" {community} parking elevator noise',
        f'"{building_name}" dubai marina jbr review long term',
    ]
    results = []
    for q in queries:
        try:
            qs = urllib.parse.quote(q)
            url = f"https://html.duckduckgo.com/html/?q={qs}"
            html = fetch_url(url, timeout=FETCH_TIMEOUT)
            snippets = re.findall(r'<a[^>]*result__snippet[^>]*>(.*?)</a>', html, re.DOTALL)
            count_this_q = 0
            for s in snippets[:6]:
                txt = re.sub(r'<[^>]+>', ' ', s)
                txt = re.sub(r'\s+', ' ', txt).strip()
                if len(txt) > 30:
                    results.append(f"[{q[:60]}...] {txt[:300]}")
                    count_this_q += 1
                if count_this_q >= 4: break
            time.sleep(FETCH_DELAY)
        except Exception:
            continue
        if len(results) >= 25: break
    return {"queries": queries, "snippets": results[:25]}


SCHEMA_PROMPT = '''Sen Dubai gayrimenkul araştırma asistanısın. Aşağıda bir bina hakkında ham veri var. Bu veriyi tarayıp aşağıdaki Türkçe JSON şemasını ÜRET. Sadece JSON çıktısı ver, başka metin YOK.

🔍 ÖNCE WEB ARAMASI YAP (ZORUNLU):
WebSearch tool'unu MUTLAKA kullan — bina ismini Google'da ara. En az 5 farklı sorgu:
1. "<bina_adı>" <community> review
2. "<bina_adı>" reddit dubai apartment
3. "<bina_adı>" dubai expat tenant review
4. "<bina_adı>" maintenance pest cockroach mold
5. "<bina_adı>" parking elevator concierge

Sonra ilgili görünen URL'leri WebFetch ile aç. Bayut.com/buildings/, expatforum, reddit.com/r/dubai, reviews siteleri öncelikli.

PropertyFinder yorum sayfasını da WebFetch ile aç (URL aşağıda verildi). PF yorumları en güvenilir kaynak.

Tüm bulguları aşağıdaki KURALLARA göre sentezle. Bayut/Dubizzle yorumları varsa onları da dahil et.

ÖNEMLİ KURALLAR:
- Sadece KANITLI bilgi yaz. Veride yoksa "val: null, conf: low, evidence: []" bırak.
- Skorlar 1-5 ölçeğinde tam sayı:
  * 5 = mükemmel
  * 4 = iyi
  * 3 = orta
  * 2 = sorunlu
  * 1 = ciddi sorunlu
  * 0 = eleyici
- 6 kriter: parking, pets, smell_pest, courier, liveliness, demographics
- Smell/pest için DRENAJ/KÜF/BÖCEK/HAMAMBÖCEK/KOKU kelimeleri varsa puan düşür (ya 2 ya 3). Yoksa 4 veya 5.
- Pets için "pet-friendly, dog walks, cat allowed" varsa 4-5. "no pets, pet ban" varsa 0-1.
- Confidence: high (3+ bağımsız kaynak teyit), med (1-2 kaynak), low (sadece dolaylı sinyal).
- evidence: **HER scores dimension için EN AZ 3 FARKLI kaynak URL** zorunlu (PF + Bayut + Reddit/ExpatForum/TripAdvisor kombinasyonu). Tek URL → kabul edilmez, daha derin ara. WebSearch tool ile 5+ sorgu çalıştır, gerçek URL'leri evidence'a yaz. Generic text ("DuckDuckGo Web Search", "PropertyFinder Building Reviews" gibi) yerine GERÇEK URL koy. Veride hiçbir kanıt yoksa val=null + evidence=[] bırak.
- Flags: red (yangın, asansör arızası, smell sorunu, drenaj), green (yenileme, pet-friendly, iyi bakım).
- recommendation: İLK SATIRDA segment kelimesi YASAK (algoritma otomatik atayacak). 2-3 paragraf Türkçe özet ver: sakinler ne diyor, ne riskli, ne iyi.
- overall_assessment: Tek paragraf sentez, Türkçe.
- **DEVELOPER + YEAR ZORUNLU ARAMA**: `developer` (kim yaptı) + `year_completed` (tamamlanma yılı) alanlarını MUTLAKA doldur. Bilinmiyorsa "DenedimAmaYok" yaz, null değil. Şu kaynakları SIRAYLA aç:
  1. Bayut buildings/<slug>/ → article body içinde developer + year geçer
  2. Emaar/DAMAC/Nakheel/Select Group/Sobha resmi developer sayfaları
  3. PropertyFinder area-insights/dubai/<community> + Wikipedia "<bina_adı> Dubai"
  4. WebSearch: "<bina_adı>" Dubai developer year built completion
  5. Reddit /r/dubai bina tartışmaları
  Sample dolu: `{"developer": "Emaar Properties", "year_completed": 2018}`. **%28 doluluk yetersiz, hedef %90+.**
- Hiçbir uydurma yok — veride olmayan bir şeyi yazma.

JSON şeması:
{
  "building_name": "<bina adı>",
  "community": "<bölge>",
  "fetched_at": "<ISO datetime>",
  "sources": {"pf_building_reviews": "<URL>", "websearch_queries": ["..."]},
  "pf_overall_rating": {"score": <float or null>, "count": <int or null>},
  "pf_breakdown": {"maintenance": <float or null>, "staff_security": <float or null>, "gym_pool": <float or null>, "child_friendly": <float or null>, "peace_and_quiet": <float or null>, "traffic_accessibility": <float or null>, "guest_parking": <float or null>},
  "recommendation": "<Türkçe paragraf>",
  "overall_assessment": "<Türkçe paragraf>",
  "developer": "<geliştirici firma adı, denedim ama yok ise 'DenedimAmaYok'>",
  "year_completed": "<tamamlanma yılı int, denedim ama yok ise 'DenedimAmaYok'>",
  "developer_year": "<eski format — Türkçe paragraf 'Emaar Properties (2018)' veya 'null'>",
  "scores": {
    "parking": {"val": <int|null>, "conf": "<high|med|low>", "evidence": [{"quote": "...", "source": "URL"}]},
    "pets": {"val": <int|null>, "conf": "...", "evidence": [...]},
    "smell_pest": {"val": <int|null>, "conf": "...", "evidence": [...]},
    "courier": {"val": <int|null>, "conf": "...", "evidence": [...]},
    "liveliness": {"val": <int|null>, "conf": "...", "evidence": [...]},
    "demographics": {"val": <int|null>, "conf": "...", "evidence": [...]}
  },
  "flags": [{"kind": "red|green", "title": "...", "body": "...", "source_url": "..."}],
  "coordinates": null
}
'''


def run_claude(prompt: str) -> str:
    """Claude CLI'ı subprocess ile çağır — WebSearch + WebFetch tool'lar aktif.
    Opus 4.8 sentez + canlı web arama. Test edildi 2026-06-10: zengin Türkçe yanıt + kaynak URL.
    """
    try:
        result = subprocess.run(
            [
                "claude", "--print",
                "--model", CLAUDE_MODEL,
                "--allowedTools", "WebSearch,WebFetch",
            ],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=CLAUDE_TIMEOUT,
        )
        if result.returncode != 0:
            raise RuntimeError(f"claude exit {result.returncode}: {result.stderr[:200]}")
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        raise RuntimeError("claude timeout")


def extract_json(text: str) -> dict:
    """Claude çıktısından JSON'u çıkar."""
    # Code fence içinde olabilir
    m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if m:
        text = m.group(1)
    # İlk { ile son } arası
    s = text.find("{")
    e = text.rfind("}")
    if s >= 0 and e > s:
        text = text[s:e+1]
    return json.loads(text)


def generate_research(community: str, building_name: str, pf_data: dict, web_data: dict, coords: dict | None) -> dict:
    """Ham veriyi Claude'a sunup research JSON üret."""
    cat_str = ', '.join(f"{k}={v}" for k, v in (pf_data.get('category_breakdown') or {}).items()) or '(yok)'

    # WebSearch + WebFetch için kanıt önerileri
    comm_slug_v = community_slug_for_url(community)
    bn_slug_v = slugify(building_name)
    fetch_urls = [
        f"https://www.propertyfinder.ae/en/building-reviews/dubai/{comm_slug_v}-{bn_slug_v}.html",
        f"https://www.bayut.com/buildings/{bn_slug_v}/",
        f"https://dubai.dubizzle.com/buildings/{bn_slug_v}/",
    ]

    raw_section = f"""## PropertyFinder Building Reviews (ön-fetch ile yapısal)
URL: {pf_data.get('url')}
Bulundu: {pf_data.get('found')}
Genel puan: {pf_data.get('rating')} / 5  ({pf_data.get('review_count')} yorum)
Kategori dağılımı: {cat_str}

Sakin yorumları (binadan ve civarından):
{pf_data.get('reviews_text', pf_data.get('text', ''))[:6000]}

## WebFetch ile MUTLAKA AÇILACAK URL'ler (sırayla)
{chr(10).join(f'- {u}' for u in fetch_urls)}

## WebSearch ile MUTLAKA YAPILACAK Google sorguları
- "{building_name}" "{community}" review tenant
- "{building_name}" reddit dubai apartment review
- "{building_name}" dubai expat forum tenant review
- "{building_name}" maintenance pest cockroach mold cleanliness
- "{building_name}" pets cat dog allowance policy
- "{building_name}" parking elevator concierge service
- "{building_name}" Dubai developer year tower spec

Gerçek hayatta yorum, sakin geri bildirimi, fotoğraf, video, geliştirici/yıl bilgisi ARA.

## DuckDuckGo Web Snippet'leri (yardımcı, sınırlı — boş olabilir, sen yine kendin ara)
Sorgular: {web_data.get('queries', [])}

Snippet'ler:
"""
    for s in web_data.get("snippets", []):
        raw_section += f"- {s}\n"

    prompt = f"""{SCHEMA_PROMPT}

BİNA: {building_name}
BÖLGE: {community}
KOORDİNAT: {coords}

HAM VERİ:
{raw_section}

Yukarıdaki veriden TÜRKÇE JSON üret. Sadece JSON, başka metin yok."""

    out = run_claude(prompt)
    try:
        data = extract_json(out)
    except Exception as e:
        # Raw çıktıyı kaydet, debug için
        (RAW_RESEARCH / f"{slugify(community)}__{slugify(building_name)}__raw.txt").write_text(
            f"PROMPT:\n{prompt[:2000]}\n\n---OUTPUT---\n{out}"
        )
        raise RuntimeError(f"JSON parse fail: {e}")

    # Coordinates'ı her zaman ekle (PF'den geliyorsa)
    if coords and isinstance(coords, dict) and coords.get("lat"):
        data["coordinates"] = coords
    return data


# Hedef bölgeler — sadece bu listede olan binalar research yapılır
# 2026-06-11 ÇIKARILDI (Oğuz "uzak"): business bay (14km), palm jumeirah (16km), al wasl (17km), downtown dubai (19km)
# 2026-06-11 EKLENDİ: jumeirah village circle (JVC, 6.4km) — "al wasl yerine yeni hedef JVC"
ALLOWED_COMMUNITIES = {
    "dubai marina", "jumeirah beach residence", "jbr",
    "bluewaters", "bluewaters island",
    "jumeirah lake towers", "jlt",
    "city walk",
    "jumeirah village circle", "jvc",
}


def enumerate_missing_buildings(all_buildings: bool = False) -> list:
    """listings.json'dan eleyici geçen, hedef bölgede, research'i olmayan binaları döndür.

    all_buildings=True iken: ALLOWED_COMMUNITIES + must_have_check filtrelerini bypass et,
    tüm 3736 unique binayı kapsama al. 2nd batch için.
    """
    with open(LISTINGS) as f:
        data = json.load(f)
    listings = data.get("listings", data)
    seen = set()
    missing = []
    for L in listings:
        if not all_buildings and not (L.get("must_have_check") or {}).get("all_passed"):
            continue
        com = (L.get("community") or "").strip()
        bn = (L.get("building_name") or "").strip()
        if not com or not bn or bn.lower() == com.lower():
            continue
        if not all_buildings and com.lower() not in ALLOWED_COMMUNITIES:
            continue
        key = (com, bn)
        if key in seen:
            continue
        seen.add(key)
        if research_file_path(com, bn).exists():
            continue
        coords = L.get("coordinates")
        missing.append({"community": com, "building_name": bn, "coordinates": coords})
    return missing


def archive_empty_auto_research() -> int:
    """Auto-generated boş research'leri arşivle (retry için)."""
    import shutil
    archive_dir = RESEARCH_DIR / "_archive" / f"{datetime.now():%Y%m%d-%H%M%S}-empty-pre-retry"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived = 0
    for fn in RESEARCH_DIR.glob("*.json"):
        try:
            d = json.loads(fn.read_text())
        except Exception:
            continue
        # Sadece auto-generated (websearch_queries var) ve boş olanları arşivle
        if not d.get("sources", {}).get("websearch_queries"):
            continue
        scores = d.get("scores") or {}
        n = sum(1 for s in scores.values() if isinstance(s, dict) and s.get("val") is not None)
        if n <= 1:
            shutil.move(str(fn), archive_dir / fn.name)
            archived += 1
    return archived


_log_lock = None  # initialized in main()


def process_one_building(b: dict, idx: int, total: int, log) -> bool:
    """Tek bir bina için PF fetch + WebSearch + Claude subprocess + dosya yaz.
    Thread-safe — her worker bağımsız çalışır.
    Returns True on success.
    """
    com, bn = b["community"], b["building_name"]
    log(f"[{idx}/{total}] ▶ BAŞLA: {com} | {bn}")
    try:
        pf = fetch_pf_building_reviews(com, bn)
        log(f"[{idx}/{total}]   PF: {'✓' if pf.get('found') else '✗'} (rating={pf.get('rating')}, count={pf.get('review_count')})")
        time.sleep(FETCH_DELAY)
        web = fetch_web_search(bn, com)
        log(f"[{idx}/{total}]   Web: {len(web.get('snippets', []))} snippet")
        time.sleep(FETCH_DELAY)
        data = generate_research(com, bn, pf, web, b.get("coordinates"))
        data.setdefault("sources", {})
        data["sources"]["pf_building_reviews"] = pf.get("url")
        data["sources"]["websearch_queries"] = web.get("queries", [])
        data["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        path = research_file_path(com, bn)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        log(f"[{idx}/{total}]   ✓ YAZILDI: {path.name}")
        return True
    except Exception as e:
        log(f"[{idx}/{total}]   ✗ HATA: {type(e).__name__}: {str(e)[:200]}")
        return False


def main(limit: int | None = None, only_log: bool = False, archive_first: bool = False, all_buildings: bool = False, workers: int = 5, worklist_file: str | None = None):
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed

    log_path = LOG / f"auto_research_{datetime.now():%Y%m%d_%H%M%S}.log"
    log_lock = threading.Lock()

    def log(msg):
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        with log_lock:
            print(line, flush=True)
            with log_path.open("a") as f:
                f.write(line + "\n")

    if archive_first:
        n = archive_empty_auto_research()
        log(f"Arşivlendi (yeniden denemek için): {n} boş auto-research")

    # Worklist file desteği — BIFROST ile iş paylaşımı için
    # 2026-06-11 Oğuz: "bifrost ile bölün, paralel daha hızlı bitsin"
    if worklist_file:
        try:
            wl = json.loads(Path(worklist_file).read_text())
            missing = wl.get("buildings", wl) if isinstance(wl, dict) else wl
            # Skip already done
            missing = [b for b in missing if not research_file_path(b["community"], b["building_name"]).exists()]
            log(f"Worklist file: {worklist_file} → {len(missing)} bina (mevcut research dosyaları skip edildi)")
        except Exception as e:
            log(f"Worklist file hata: {e} → fallback enumerate")
            missing = enumerate_missing_buildings(all_buildings=all_buildings)
    else:
        missing = enumerate_missing_buildings(all_buildings=all_buildings)
        log(f"Eksik research: {len(missing)} bina (all_buildings={all_buildings})")

    if only_log:
        for b in missing[:30]:
            log(f"  - {b['community']} | {b['building_name']}")
        return

    targets = missing if limit is None else missing[:limit]
    log(f"İşlem: {len(targets)} bina (limit={limit}, workers={workers})")

    ok_count = 0
    fail_count = 0
    completed = 0
    total = len(targets)
    counter_lock = threading.Lock()

    def worker_task(args):
        nonlocal ok_count, fail_count, completed
        idx, b = args
        result = process_one_building(b, idx, total, log)
        with counter_lock:
            completed += 1
            if result:
                ok_count += 1
            else:
                fail_count += 1
            if completed % 10 == 0:
                log(f"📊 İlerleme: {completed}/{total} ({ok_count} ✓, {fail_count} ✗)")
        return result

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(worker_task, (i + 1, b)) for i, b in enumerate(targets)]
        for _ in as_completed(futures):
            pass

    log(f"\n🏁 Bitti: {ok_count} başarılı, {fail_count} başarısız (toplam {total})")


if __name__ == "__main__":
    import sys
    limit = None
    only_log = False
    workers = 5  # default 5 paralel worker
    archive_first = "--retry" in sys.argv
    all_buildings = "--all-buildings" in sys.argv
    if "--limit" in sys.argv:
        i = sys.argv.index("--limit")
        limit = int(sys.argv[i+1])
    if "--workers" in sys.argv:
        i = sys.argv.index("--workers")
        workers = int(sys.argv[i+1])
    if "--list" in sys.argv:
        only_log = True
    worklist_file = None
    if "--worklist-file" in sys.argv:
        i = sys.argv.index("--worklist-file")
        worklist_file = sys.argv[i+1]
    main(limit=limit, only_log=only_log, archive_first=archive_first, all_buildings=all_buildings, workers=workers, worklist_file=worklist_file)
