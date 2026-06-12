#!/usr/bin/env python3
"""Score listings + render comparison panel HTML.

Idealista split-view tasarımı (2026-06-09 redesign):
- Sol %48 sticky Leaflet harita + sağ %52 dikey kart listesi
- Plus Jakarta Sans + Karla, denim/orange/sage paleti
- 160-180px kart yüksekliği, foto carousel + 2x2+1 action grid
- Hamburger menü: Ana / Shortlist / Kararsız / Elenenler
- 9 filtre: bölge, fiyat, ödeme, pet, eşya, BR (yeni), segment (yeni), min skor (yeni), sıralama

Fonksiyonel logic (score_listing, load_research, load_distance, segment parse,
duplicate grouping, action API, notes, gallery modal, map sync) v1'den korundu.
"""
import html as html_mod
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

PARSED = Path("/home/borsa/projects/dubai-search/homes/data/parsed/listings.json")
OUT_DIR = Path("/home/borsa/projects/dubai-search/homes/frontend")
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_HTML = OUT_DIR / "index.html"

# Mazaya Business Avenue BB1, JLT — Wikipedia: 25°04′08″N 55°08′44″E
WORK = {"lat": 25.0689, "lng": 55.1456, "name": "Mazaya BB1 (iş, JLT)"}
MARINA_CENTER = {"lat": 25.0772, "lng": 55.1392}
AED_USD = 3.6725


def haversine_km(lat1, lng1, lat2, lng2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fmt_aed(v):
    if v is None: return "—"
    return f"{int(v):,}".replace(",", ".")


def fmt_usd(v):
    if v is None: return ""
    return f"${int(v / AED_USD):,}".replace(",", ".")


def conf_class(c):
    return {"high": "conf-high", "med": "conf-med", "low": "conf-low"}.get(c, "conf-med")


def conf_label(c):
    return {"high": "Yüksek", "med": "Orta", "low": "Düşük"}.get(c, "Orta")


RESEARCH_DIR = Path("/home/borsa/projects/dubai-search/homes/data/research")
DISTANCE_DIR = Path("/home/borsa/projects/dubai-search/homes/data/distances")


def load_distance(lat, lng):
    """OSRM+OSM cache'ten gerçek mesafe oku. Kuş uçuşu fallback YOK."""
    if not lat or not lng:
        return {}
    path = DISTANCE_DIR / f"{round(lat,5):.5f}_{round(lng,5):.5f}.json"
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return {}
    return {}


def load_research(community, building_name):
    """Bina için research JSON'u yükle (varsa). Yoksa boş döner."""
    slug = re.sub(r"[^a-z0-9]+", "-", (community or "").lower()).strip("-")
    bslug = re.sub(r"[^a-z0-9]+", "-", (building_name or "").lower()).strip("-")
    path = RESEARCH_DIR / f"{slug}__{bslug}.json"
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return {}
    return {}


def building_distance(coords):
    """Bina coords → mesafe bilgisi. Kuş uçuşu KANITLI, walk/drive ETİKETLİ tahmin."""
    if not coords or not coords.get("lat") or not coords.get("lng"):
        return {}
    km = haversine_km(WORK["lat"], WORK["lng"], coords["lat"], coords["lng"])
    walk_estimate = round(km / 4.5 * 60)
    drive_estimate = round(km / 30 * 60)
    return {
        "work_km_birdseye": round(km, 2),
        "work_walk_estimate_min": walk_estimate,
        "work_drive_estimate_min": drive_estimate,
        "note": "Kuş uçuşu mesafe ve tahmini süre — gerçek yol mesafesi daha uzundur",
    }


# ─────── Developer & Premium ───────
# 2026-06-11 eklendi: kart üzerinde Emaar/DAMAC vs rozet + filter
# Premium dev tanımı: Dubai pazarının köklü/lider 10 geliştiricisi (hükümet bağlantılı + lüks özel + tier-2 büyüyen)
PREMIUM_DEVELOPERS = {
    "emaar", "damac", "nakheel", "select group", "sobha", "meraas",
    "dubai properties", "azizi", "ellington", "binghatti",
}


def normalize_developer(name: str) -> str:
    """Developer ad varyantlarını ortak slug'a indirger (CSS class + filter için)."""
    if not name:
        return ""
    n = str(name).lower().strip()
    aliases = {
        "emaar properties": "emaar", "emaar group": "emaar", "emaar misr": "emaar",
        "damac properties": "damac", "damac group": "damac",
        "nakheel properties": "nakheel", "nakheel pjsc": "nakheel",
        "select group dubai": "select group",
        "sobha realty": "sobha", "sobha llc": "sobha",
        "meraas holding": "meraas", "dubai holding": "dubai properties",
        "binghatti developers": "binghatti",
        "ellington properties": "ellington",
        "azizi developments": "azizi",
    }
    for k, v in aliases.items():
        if k in n:
            return v
    return " ".join(n.split()[:2])


# ─────── Scoring ───────
def score_listing(l: dict) -> dict:
    """Sadece KANITLI veriden üretilir. Amenity flag'leri (PF JSON), fiyat, m², mesafe (OSRM gerçek yol veya kuş uçuşu)."""
    amen = l["amenities"]
    research = load_research(l.get("community", ""), l.get("building_name", ""))
    research_flags = research.get("flags", []) if research else []
    research_scores = research.get("scores") if research else None
    overall_assessment = research.get("overall_assessment") if research else None
    recommendation = research.get("recommendation") if research else None
    auto_segment = research.get("auto_segment") if research else None
    real_distance = research.get("real_distance_to_bb1") if research else None
    coords = l.get("coordinates") or {}
    cached_dist = load_distance(coords.get("lat"), coords.get("lng"))
    if not real_distance and cached_dist:
        real_distance = {
            "driving_source": cached_dist.get("driving_source"),
            "driving_km": cached_dist.get("driving_km"),
            "driving_min": cached_dist.get("driving_min"),
            "walking_source": cached_dist.get("walking_source"),
            "walking_km": cached_dist.get("walking_km"),
            "walking_min": cached_dist.get("walking_min"),
        }
    real_distance_marina = None
    if (l.get("community") or "").strip().lower() != "dubai marina" and cached_dist:
        if cached_dist.get("marina_driving_km") is not None:
            real_distance_marina = {
                "driving_km": cached_dist.get("marina_driving_km"),
                "driving_min": cached_dist.get("marina_driving_min"),
                "walking_km": cached_dist.get("marina_walking_km"),
                "walking_min": cached_dist.get("marina_walking_min"),
                "driving_source": cached_dist.get("marina_driving_source"),
                "walking_source": cached_dist.get("marina_walking_source"),
            }

    amenity_score = 0
    amenity_breakdown = {}
    if amen["chiller_free"]:
        amenity_score += 3
        amenity_breakdown["chiller_free"] = "+3 (yıllık ~10-18k AED tasarruf)"
    if amen["pool"] or amen["shared_pool"] or amen["private_pool"]:
        amenity_score += 1
        amenity_breakdown["pool"] = "+1"
    if amen["gym"]:
        amenity_score += 2
        amenity_breakdown["gym"] = "+2 (kullanıcı isteği — spor salonu sağlıklı yaşam için pozitif)"

    criteria_total = 0
    criteria_scored_count = 0
    criteria_null_count = 0
    scores_vals = []
    if research_scores:
        for key in ["parking", "pets", "smell_pest", "courier", "liveliness", "demographics"]:
            s = research_scores.get(key, {})
            v = s.get("val")
            if v is not None:
                criteria_total += v
                criteria_scored_count += 1
                scores_vals.append(v)
            else:
                criteria_null_count += 1
    scores_mean = (sum(scores_vals) / len(scores_vals)) if scores_vals else None

    pf_breakdown = research.get("pf_breakdown") if research else None
    pf_vals = [v for v in (pf_breakdown or {}).values() if isinstance(v, (int, float))]
    pf_mean = (sum(pf_vals) / len(pf_vals)) if pf_vals else None

    if scores_mean is not None and pf_mean is not None:
        aggregate = 0.6 * scores_mean + 0.4 * pf_mean
    elif scores_mean is not None:
        aggregate = scores_mean
    elif pf_mean is not None:
        aggregate = pf_mean
    else:
        aggregate = None

    base_50 = (aggregate * 10) if aggregate is not None else 0

    quality_fails = []
    penalty = 0
    smell_red_flag_in_research = False
    non_smell_red_count = 0
    if research:
        KW_SMELL = ['drenaj','drain','koku','smell','küf','mold','böcek','pest',
                    'hamamböcek','cockroach','sewage','kanalizasyon','rutubet','damp',
                    'leak','su basıncı','water pressure']
        for f in (research.get("flags") or []):
            if f.get("kind") != "red":
                continue
            tb = ((f.get("title") or "") + " " + (f.get("body") or "")).lower()
            if any(k in tb for k in KW_SMELL):
                smell_red_flag_in_research = True
            else:
                non_smell_red_count += 1

    if research_scores:
        s = research_scores
        sm = s.get("smell_pest", {})
        if sm.get("val") is not None and sm["val"] <= 3:
            quality_fails.append({"key": "smell_pest", "label": "Koku/böcek riski", "icon": "ti-bug"})
            penalty += 10
        elif sm.get("val") == 4 and smell_red_flag_in_research:
            quality_fails.append({"key": "smell_pest_borderline", "label": "Koku riski (smell=4 + drenaj flag)", "icon": "ti-bug"})
            penalty += 5
        pt = s.get("pets", {})
        if pt.get("val") is not None and pt["val"] <= 2:
            quality_fails.append({"key": "pets", "label": "Pet sorunu", "icon": "ti-paw"})
            penalty += 5
        pk = s.get("parking", {})
        if pk.get("val") == 0:
            quality_fails.append({"key": "parking", "label": "Otopark yok", "icon": "ti-parking"})
            penalty += 3
        kr = s.get("courier", {})
        if kr.get("val") == 0:
            quality_fails.append({"key": "courier", "label": "Kurye riski", "icon": "ti-package"})
            penalty += 3
    if non_smell_red_count >= 2:
        quality_fails.append({"key": "many_red_flags", "label": f"{non_smell_red_count} red flag (yangın/asansör/vs)", "icon": "ti-flag"})
        penalty += 3

    # Developer + premium kontrol (Premium bonus hesaplaması için)
    # 2026-06-11 agent FP raporu sonrası: SADECE verified_dev_year=true ise Premium bonus uygula
    # (yanlış pozitif "Sobha Metro" / JVC "Nakheel community" gibi match'ler skor şişirmeyecek)
    developer_raw = (research.get("developer") if research else None) or ""
    year_completed = (research.get("year_completed") if research else None)
    if not developer_raw:
        dy = (research.get("developer_year") if research else None) or ""
        if dy and dy != "DenedimAmaYok":
            developer_raw = dy
    developer_norm = normalize_developer(developer_raw)
    is_verified_dev = bool(research and research.get("verified_dev_year") is True) if research else False
    # is_premium_dev artık iki şart: dev premium listesinde + verified=true
    is_premium_dev = (developer_norm in PREMIUM_DEVELOPERS) and is_verified_dev

    # Mesafe bonusu/cezası — 2026-06-11 (Oğuz: "iş yeri ≤30dk yürüme bonus, marina dışı ek bonus, uzak olanlar -1-2 puan + UZAK etiket")
    distance_bonus = 0.0
    is_far = False
    bb1_walk_min = None
    marina_drive_min = None
    if real_distance and real_distance.get("walking_min") is not None:
        bb1_walk_min = real_distance.get("walking_min")
    if real_distance_marina and real_distance_marina.get("driving_min") is not None:
        marina_drive_min = real_distance_marina.get("driving_min")
    community_low = (l.get("community") or "").strip().lower()
    is_marina_area = community_low in ("dubai marina", "marina")

    # Bonus: BB1 yürüme ≤40 dk → +2 (2026-06-12 Oğuz: 30 dk dar → 40 dk yumuşat)
    if bb1_walk_min is not None and bb1_walk_min <= 40:
        distance_bonus += 2.0
        # Marina dışı için ek bonus: Marina drive ≤35 dk → +1
        if not is_marina_area and marina_drive_min is not None and marina_drive_min <= 35:
            distance_bonus += 1.0
    # Penalty: BB1 yürüme >45 dk (veya yok) ve drive >25 dk → -2 + UZAK etiket
    bb1_drive_min_local = real_distance.get("driving_min") if real_distance else None
    if bb1_drive_min_local is not None and bb1_drive_min_local > 25:
        distance_bonus -= 2.0
        is_far = True
        flags.append({
            "kind": "red", "title": "İş yerine uzak",
            "body": f"BB1 (Mazaya JLT) sürüş {bb1_drive_min_local} dakika — günlük gidiş-dönüş yorucu olabilir",
            "source": "OSRM yol mesafesi"
        })
    # Marina dışı + Marina drive >45 dk → ek -1
    if not is_marina_area and marina_drive_min is not None and marina_drive_min > 45:
        distance_bonus -= 1.0
        flags.append({
            "kind": "red", "title": "Marina'dan uzak",
            "body": f"Marina sürüş {marina_drive_min} dakika — sosyal/eğlence için uzak",
            "source": "OSRM yol mesafesi"
        })

    # Research yoksa skor "BİLGİ YETERSİZ" — kullanıcıyı "3/50" diye yanıltma
    # AMA Premium developer ise default 30/50 (sıralamada yukarı çıksın)
    if aggregate is None and criteria_scored_count == 0:
        if is_premium_dev:
            total_score_50 = max(0.0, min(50.0, 30.0 + distance_bonus))
            raw_total_50 = 30.0
        else:
            total_score_50 = None
            raw_total_50 = None
    else:
        total_score_50 = max(0, round(base_50 + amenity_score - penalty + distance_bonus, 1))
        raw_total_50 = round(base_50 + amenity_score, 1)
        # Premium developer bonus (+3)
        if is_premium_dev:
            total_score_50 = min(50.0, total_score_50 + 3.0)
            raw_total_50 = min(50.0, raw_total_50 + 3.0)
        # 2026-06-12 Oğuz: Yeni bina + premium verified ek bonus (+3) — "yenilik iyidir"
        _is_new_trusted = is_premium_dev and bool(research.get("verified_dev_year") if research else False)
        _ev_val = (research.get("auto_segment") if research else {} or {}).get("evidence", 99) if research else 99
        if _is_new_trusted and _ev_val < 3:
            total_score_50 = min(50.0, total_score_50 + 3.0)
            raw_total_50 = min(50.0, raw_total_50 + 3.0)
    quality_rejected = any(f["key"] in ("smell_pest", "pets") for f in quality_fails)

    # Cap'leri sadece total_score_50 None değilse uygula (research yoksa "?" göstereceğiz)
    if total_score_50 is not None:
        if research_scores:
            sm_val = (research_scores.get("smell_pest") or {}).get("val")
            if sm_val == 4:
                if smell_red_flag_in_research:
                    total_score_50 = min(total_score_50, 35.0)
                else:
                    total_score_50 = min(total_score_50, 45.0)
            elif sm_val is None and (scores_mean is not None or pf_mean is not None):
                total_score_50 = min(total_score_50, 45.0)
        auto_seg_data = research.get("auto_segment") if research else None
        evidence_val = (auto_seg_data or {}).get("evidence", 0)
        # 2026-06-12 Oğuz: cap KALDIR — yeni/yorumu az binayı skor üzerinden cezalandırma.
        # Bunun yerine "manuel araştırma gerekli" flag → rozet + filtre.
        # (eski evidence cap'leri 30/40/45 silindi)
    else:
        auto_seg_data = research.get("auto_segment") if research else None

    raw_total_35 = criteria_total + amenity_score
    total_score_35 = max(0, raw_total_35 - len([f for f in quality_fails if f["key"] in ("smell_pest","pets","parking","courier")]) * 5)

    cheques = l.get("payment_cheques")

    coords = l.get("coordinates") or {}
    dist = {}
    if coords.get("lat") and coords.get("lng"):
        km_work = haversine_km(WORK["lat"], WORK["lng"], coords["lat"], coords["lng"])
        dist["work_km_birdseye"] = round(km_work, 2)
        km_marina = haversine_km(MARINA_CENTER["lat"], MARINA_CENTER["lng"], coords["lat"], coords["lng"])
        dist["marina_km_birdseye"] = round(km_marina, 2)

    flags = []
    md = l.get("market_data") or {}
    pct = md.get("price_vs_average_pct")
    avg = md.get("area_average_rent")
    if pct is not None and avg and pct < -10:
        flags.append({
            "kind": "green",
            "title": f"Bölge ortalamasından %{abs(pct):.0f} ucuz",
            "body": f"Bölge ort. {int(avg):,} AED, bu {l['price_aed_yearly']:,} AED",
            "source": "PropertyFinder priceComparisonsData",
        })
    if amen["chiller_free"]:
        flags.append({"kind": "green", "title": "Chiller Free", "body": "PF amenity flag (chiller maliyeti DEWA içinde)", "source": "PF amenities"})
    if amen["covered_parking"]:
        flags.append({"kind": "green", "title": "Kapalı otopark", "body": "PF amenity flag", "source": "PF amenities"})
    if cheques == 1:
        flags.append({"kind": "red", "title": "Tek çek", "body": f"PF description: yıllık {l['price_aed_yearly']:,} AED peşin", "source": "PF description"})
    elif cheques and cheques >= 4:
        flags.append({"kind": "green", "title": f"{cheques} çek kabul", "body": "PF description", "source": "PF description"})

    for rf in research_flags:
        flags.append({
            "kind": rf["kind"],
            "title": rf["title"],
            "body": rf["body"],
            "source": rf.get("source_url", ""),
        })

    return {
        **l,
        "overall_assessment": overall_assessment,
        "recommendation": recommendation,
        "amenity_score": amenity_score,
        "amenity_max": 5,
        "amenity_breakdown": amenity_breakdown,
        "criteria_total": criteria_total,
        "criteria_max": 30,
        "criteria_scored_count": criteria_scored_count,
        "criteria_null_count": criteria_null_count,
        "scores_mean": scores_mean,
        "pf_mean": pf_mean,
        "aggregate": aggregate,
        "base_50": base_50,
        "raw_total_50": raw_total_50,
        "total_score_50": total_score_50,
        "raw_total_35": raw_total_35,
        "penalty": penalty,
        "total_score_35": total_score_35,
        "quality_fails": quality_fails,
        "quality_rejected": quality_rejected,
        "distance": dist,
        "flags": flags,
        "research_scores": research_scores,
        "auto_segment": auto_segment,
        "real_distance_to_bb1": real_distance,
        "real_distance_to_marina": real_distance_marina,
        "developer_raw": developer_raw,
        "developer_norm": developer_norm,
        "is_premium_dev": is_premium_dev,
        "year_completed": year_completed,
        # 2026-06-12 Oğuz: kanıt zayıfsa skor düşürme YOK, ama "manuel araştırma gerekli" tagı ekle
        "manuel_research_needed": ((auto_segment or {}).get("evidence", 99) < 3) if research else True,
    }


def developer_pill_html(developer_raw: str, year, is_premium: bool) -> str:
    """Kart üstünde gösterilen developer rozetini üretir."""
    if not developer_raw or developer_raw in ("DenedimAmaYok", "null", "None"):
        return ""
    norm = normalize_developer(developer_raw)
    css_class = f"dev-{norm.replace(' ', '-')}" if norm else "dev-other"
    if not is_premium:
        css_class += " dev-other"
    star = "⭐" if is_premium else "🏗"
    year_str = f" · {year}" if year and str(year) not in ("DenedimAmaYok", "null", "None") else ""
    return f'<span class="dev-pill {css_class}" data-dev="{esc(norm)}" data-premium="{1 if is_premium else 0}" title="Geliştirici: {esc(developer_raw)}">{star} {esc(developer_raw)}{esc(year_str)}</span>'


def esc(s):
    if s is None: return ""
    return html_mod.escape(str(s))


def segment_label_from_auto(seg_code):
    """Algoritma çıktısı kodunu (EN-GUCLU, GUCLU, ...) → (css_key, görünür etiket)"""
    mapping = {
        "EN-GUCLU": ("en-guclu", "EN GÜÇLÜ"),
        "GUCLU": ("guclu", "GÜÇLÜ"),
        "ORTA-IYI": ("orta-iyi", "ORTA-İYİ"),
        "ORTA": ("orta", "ORTA"),
        "ZAYIF": ("zayif", "ZAYIF"),
        "ELENDI": ("elendi", "ELENDİ"),
        "BILGI-YETERSIZ": ("bilgi-yetersiz", "BİLGİ YETERSİZ"),
        "YENI-BINA": ("yeni-bina", "YENİ BİNA"),
    }
    return mapping.get(seg_code, ("", ""))


def parse_segment(text):
    """Recommendation ilk satırından segment çıkar."""
    if not text:
        return ("", "")
    first_line = text.strip().split("\n", 1)[0]
    fl_upper = first_line.upper()
    if "EN GÜÇLÜ" in fl_upper or "EN İYİ" in fl_upper or "MARINA'NIN EN" in fl_upper:
        return ("en-guclu", "EN GÜÇLÜ")
    if "GÜÇLÜ ADAY" in fl_upper or "İYİ ADAY" in fl_upper:
        return ("guclu", "GÜÇLÜ")
    if "ELENDİ" in fl_upper or "ELENMI" in fl_upper:
        return ("elendi", "ELENDİ")
    if "ORTA-İYİ" in fl_upper or "ORTA-IYI" in fl_upper:
        return ("orta-iyi", "ORTA-İYİ")
    if "GÖRMEYE DEĞER" in fl_upper or "GÖR VE" in fl_upper:
        return ("orta-iyi", "GÖRMEYE DEĞER")
    if "ORTA ADAY" in fl_upper or "ORTA-RİSKLİ" in fl_upper or "ORTA RİSKLİ" in fl_upper or fl_upper.startswith("🏷️ ORTA ") or " ORTA " in fl_upper.split("—")[0]:
        return ("orta", "ORTA")
    if "ZAYIF" in fl_upper:
        return ("zayif", "ZAYIF")
    if "BİLGİ YETERSİZ" in fl_upper or "BILGI YETERSIZ" in fl_upper:
        return ("bilgi-yetersiz", "BİLGİ YETERSİZ")
    if "DİKKAT" in fl_upper:
        return ("dikkat", "DİKKAT")
    return ("", "")


# ─────── Render ───────
HEAD = r'''<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate, max-age=0">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>Dubai Homes — Idealista Stili Panel</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&family=Karla:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.css">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@tabler/icons-webfont@2.47.0/tabler-icons.min.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js"></script>
<style>
:root {
  --denim: #1E3A8A;
  --denim-dark: #152A63;
  --denim-soft: #EEF2FB;
  --orange: #EA580C;
  --orange-soft: #FFF1E7;
  --sage: #6B7F5C;
  --sage-soft: #EEF2E9;
  --red: #DC2626;
  --red-soft: #FEF2F2;
  --pink: #BE185D;
  --pink-soft: #FDF2F8;
  --gold: #F59E0B;
  --gold-soft: #FFFBEB;
  --ink: #0F172A;
  --ink-2: #334155;
  --ink-3: #64748B;
  --ink-4: #94A3B8;
  --line: #E2E8F0;
  --line-2: #EDF1F6;
  --bg: #F8FAFC;
  --white: #FFFFFF;
  --shadow-sm: 0 1px 2px rgba(15,23,42,.04), 0 1px 1px rgba(15,23,42,.03);
  --shadow-md: 0 4px 14px rgba(15,23,42,.06), 0 2px 4px rgba(15,23,42,.04);
  --shadow-lg: 0 12px 32px rgba(15,23,42,.10), 0 4px 8px rgba(15,23,42,.05);
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; }
body {
  font-family: 'Karla', sans-serif;
  color: var(--ink);
  background: var(--bg);
  font-size: 14px;
  line-height: 1.45;
  -webkit-font-smoothing: antialiased;
}
h1, h2, h3, h4, .display { font-family: 'Plus Jakarta Sans', sans-serif; letter-spacing: -0.01em; }
a { color: inherit; text-decoration: none; }

/* ===== TOP BAR ===== */
.topbar {
  position: sticky; top: 0; z-index: 1000;
  background: var(--white);
  border-bottom: 1px solid var(--line);
  height: 64px;
  display: flex; align-items: center;
  padding: 0 24px;
  gap: 20px;
}
.brand {
  display: flex; align-items: center; gap: 10px;
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 800; font-size: 17px; color: var(--ink);
}
.brand-mark {
  width: 30px; height: 30px;
  background: var(--denim); color: var(--white);
  display: flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 14px;
  border-radius: 7px;
  position: relative; overflow: hidden;
}
.brand-mark::after {
  content: ""; position: absolute; bottom: -4px; right: -4px;
  width: 12px; height: 12px;
  background: var(--orange); border-radius: 50%;
}
.brand-mark span { position: relative; z-index: 2; }
.brand-sub {
  font-family: 'Karla', sans-serif;
  font-size: 10px; font-weight: 500; color: var(--ink-3);
  letter-spacing: 0.04em; text-transform: uppercase;
}
.topbar-stats {
  display: flex; gap: 22px;
  padding-left: 20px;
  border-left: 1px solid var(--line);
}
.topbar-stat { display: flex; flex-direction: column; }
.topbar-stat-label {
  font-size: 10px; color: var(--ink-3); text-transform: uppercase; letter-spacing: 0.06em; font-weight: 600;
}
.topbar-stat-val {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 14px; font-weight: 700; color: var(--ink);
}
.topbar-stat-val em { font-style: normal; color: var(--orange); font-weight: 700; font-size: 11px; }
.topbar-spacer { flex: 1; }
.info-btn-top {
  background: var(--denim-soft); border: 1px solid rgba(30,58,138,.2); color: var(--denim);
  border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600;
  cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  font-family: inherit;
}
.info-btn-top:hover { background: #D7E0F0; }
.info-btn-top.active { background: var(--denim); color: white; }
.menu-btn {
  width: 40px; height: 40px;
  border-radius: 8px; background: var(--white);
  border: 1px solid var(--line);
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  flex-direction: column;
  gap: 4px;
  transition: all .15s;
  position: relative;
}
.menu-btn:hover { border-color: var(--denim); background: var(--denim-soft); }
.menu-btn span { display: block; width: 16px; height: 2px; background: var(--ink); border-radius: 2px; }
.menu-dropdown {
  position: absolute; top: 56px; right: 24px;
  background: var(--white);
  border: 1px solid var(--line);
  border-radius: 12px;
  box-shadow: var(--shadow-lg);
  min-width: 240px;
  padding: 8px;
  z-index: 1100;
  display: none;
}
.menu-dropdown.open { display: block; }
.menu-item {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  font-weight: 600; font-size: 14px;
  color: var(--ink-2);
  transition: all .12s;
}
.menu-item:hover { background: var(--denim-soft); color: var(--denim); }
.menu-item.active { background: var(--denim); color: var(--white); }
.menu-item-count {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 12px; font-weight: 700;
  background: var(--line-2); color: var(--ink-3);
  padding: 2px 8px; border-radius: 99px;
}
.menu-item.active .menu-item-count { background: rgba(255,255,255,.2); color: var(--white); }

/* ===== INFO PANEL (collapsible) ===== */
.info-panel {
  display: none; padding: 16px 24px;
  background: var(--denim-soft); border-bottom: 1px solid var(--line);
  font-size: 12.5px; line-height: 1.6;
}
.info-panel.open { display: block; }
.info-panel h3 { font-size: 13px; font-weight: 700; color: var(--denim); margin: 10px 0 4px; }
.info-panel h3:first-child { margin-top: 0; }
.info-panel ul { margin: 0 0 8px 18px; }
.info-panel p { margin: 0 0 6px; color: var(--ink-2); }

/* ===== FILTER BAR ===== */
.filter-bar {
  position: sticky; top: 64px; z-index: 900;
  background: var(--white);
  border-bottom: 1px solid var(--line);
  padding: 14px 24px 12px;
  /* 2026-06-11 Oğuz: 2 satır eşit grid — tam genişlik, sağdan toolbar-toggles sızmasın */
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 12px 18px;
  align-items: end;
}
.filter-group {
  display: flex; flex-direction: column; gap: 4px; min-width: 0;
}
.filter-bar select {
  font-family: inherit; font-size: 12px; font-weight: 600;
  color: var(--ink); background: var(--white);
  border: 1px solid var(--line); border-radius: 8px;
  padding: 7px 28px 7px 10px; cursor: pointer;
  width: 100%;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2364748B' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 8px center;
}
.filter-bar select:hover, .filter-bar select:focus { border-color: var(--denim); outline: none; }
.filter-label {
  font-size: 10px; font-weight: 700; color: var(--ink-3);
  text-transform: uppercase; letter-spacing: 0.06em;
}
.filter-counter {
  grid-column: 1 / -1;
  text-align: center;
  font-size: 12px; color: var(--ink-3);
  padding-top: 4px; margin-top: 2px;
  border-top: 1px solid var(--line);
}
/* Fiyat slider (range) */
.price-slider-wrap { position: relative; padding-top: 8px; }
.price-slider-vals {
  display: flex; justify-content: space-between;
  font-size: 11px; font-weight: 700; color: var(--ink-2);
  margin-bottom: 4px;
}
.price-slider {
  position: relative; height: 4px; background: var(--line); border-radius: 99px;
}
.price-slider input[type=range] {
  -webkit-appearance: none; appearance: none;
  position: absolute; top: -8px; left: 0; width: 100%;
  height: 20px; background: transparent; pointer-events: none;
}
.price-slider input[type=range]::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none;
  width: 16px; height: 16px; border-radius: 50%;
  background: var(--denim); border: 2px solid var(--white);
  box-shadow: 0 1px 4px rgba(0,0,0,0.2);
  cursor: grab; pointer-events: auto;
}
.price-slider input[type=range]::-moz-range-thumb {
  width: 16px; height: 16px; border-radius: 50%;
  background: var(--denim); border: 2px solid var(--white);
  cursor: grab; pointer-events: auto;
}
.price-slider-track {
  position: absolute; top: 0; height: 4px; background: var(--denim);
  border-radius: 99px;
}
.filter-toggle {
  font-family: inherit; font-size: 12px; font-weight: 600;
  background: var(--white); border: 1.5px solid var(--line);
  border-radius: 8px; padding: 6px 12px; cursor: pointer;
  color: var(--ink-2); display: inline-flex; align-items: center; gap: 6px;
  transition: all .15s ease;
}
.filter-toggle:hover { border-color: var(--ink-3); }
.filter-toggle .badge-c {
  background: var(--denim); color: var(--white);
  padding: 1px 7px; border-radius: 99px; font-size: 10px; font-weight: 700;
}
/* ============ TOGGLE ACTIVE STATES — ÇİFTE KAYNAK (body class + .active) ============ */
/* Aktif toggle stili: BÜYÜK + büyük border + scale + parlak. body.show-X VEYA .active. */
body.show-elenenler #toggle-elenenler, #toggle-elenenler.active,
body.show-kararsiz  #toggle-kararsiz,  #toggle-kararsiz.active,
body.show-humfav    #toggle-humfav,    #toggle-humfav.active,
body.show-bilge     #toggle-bilge,     #toggle-bilge.active,
body.show-yenge     #toggle-yenge,     #toggle-yenge.active,
body.show-bskararsiz #toggle-bskararsiz, #toggle-bskararsiz.active,
body.show-shortlist #toggle-shortlist, #toggle-shortlist.active {
  color: #FFFFFF !important;
  border: 3px solid #FFFFFF !important;
  font-weight: 900 !important;
  font-size: 13px !important;
  padding: 8px 18px !important;
  transform: scale(1.08) !important;
  letter-spacing: 0.04em !important;
  text-transform: uppercase !important;
}
/* Her toggle kendi parlak rengi — ÇİFTE selector */
body.show-elenenler #toggle-elenenler, #toggle-elenenler.active { background: #991B1B !important; box-shadow: 0 0 0 3px #991B1B, 0 6px 20px rgba(153,27,27,.55) !important; }
body.show-kararsiz  #toggle-kararsiz,  #toggle-kararsiz.active  { background: #CA8A04 !important; box-shadow: 0 0 0 3px #CA8A04, 0 6px 20px rgba(202,138,4,.55) !important; }
body.show-humfav    #toggle-humfav,    #toggle-humfav.active    { background: linear-gradient(135deg, #EC4899, #DB2777) !important; box-shadow: 0 0 0 3px #DB2777, 0 6px 20px rgba(219,39,119,.55) !important; }
body.show-bilge     #toggle-bilge,     #toggle-bilge.active     { background: linear-gradient(135deg, #0891B2, #06B6D4) !important; box-shadow: 0 0 0 3px #0891B2, 0 6px 20px rgba(8,145,178,.55) !important; }
body.show-yenge     #toggle-yenge,     #toggle-yenge.active     { background: linear-gradient(135deg, #65A30D, #84CC16) !important; box-shadow: 0 0 0 3px #65A30D, 0 6px 20px rgba(101,163,13,.55) !important; }
body.show-bskararsiz #toggle-bskararsiz, #toggle-bskararsiz.active { background: linear-gradient(135deg, #0891B2, #84CC16) !important; box-shadow: 0 0 0 3px #14B8A6, 0 6px 20px rgba(20,184,166,.55) !important; }
body.show-shortlist #toggle-shortlist, #toggle-shortlist.active { background: linear-gradient(135deg, #F59E0B, #FBBF24) !important; color: #1F2937 !important; box-shadow: 0 0 0 3px #F59E0B, 0 6px 20px rgba(245,158,11,.55) !important; }
/* Aktif toggle'ın badge'i */
body.show-elenenler #toggle-elenenler .badge-c,
body.show-kararsiz  #toggle-kararsiz  .badge-c,
body.show-humfav    #toggle-humfav    .badge-c,
body.show-bilge     #toggle-bilge     .badge-c,
body.show-yenge     #toggle-yenge     .badge-c,
body.show-bskararsiz #toggle-bskararsiz .badge-c,
body.show-shortlist #toggle-shortlist .badge-c {
  background: rgba(255,255,255,.35) !important;
  color: inherit !important;
  font-weight: 800 !important;
  border: 1px solid rgba(255,255,255,.5) !important;
}

/* "Tüm listeye dön" — herhangi bir mod aktifken belirir, büyük ve net */
.clear-filter-btn {
  display: none;
  font-family: inherit; font-size: 13px; font-weight: 800;
  background: var(--ink); color: var(--white);
  border: 2px solid var(--ink);
  border-radius: 10px; padding: 8px 16px; cursor: pointer;
  align-items: center; gap: 8px;
  transition: all .15s ease;
  margin-left: 4px;
  letter-spacing: 0.02em;
}
.clear-filter-btn:hover { background: var(--red); border-color: var(--red); transform: scale(1.04); }
body.show-elenenler .clear-filter-btn,
body.show-kararsiz  .clear-filter-btn,
body.show-humfav    .clear-filter-btn,
body.show-bilge     .clear-filter-btn,
body.show-yenge     .clear-filter-btn,
body.show-shortlist .clear-filter-btn { display: inline-flex; }

/* Aktif mod kart sayfasına BÜYÜK banner ekle — neyi gördüğün net olsun */
.active-mode-banner {
  display: none;
  padding: 12px 18px; margin: 0 0 14px;
  border-radius: 10px;
  font-weight: 800; font-size: 14px;
  letter-spacing: 0.02em;
  color: var(--white);
  align-items: center; gap: 10px;
  box-shadow: 0 4px 14px rgba(0,0,0,.12);
}
body.show-elenenler #active-mode-banner { display: flex; background: linear-gradient(90deg, #991B1B, #B91C1C); }
body.show-kararsiz  #active-mode-banner { display: flex; background: linear-gradient(90deg, #CA8A04, #EAB308); }
body.show-humfav    #active-mode-banner { display: flex; background: linear-gradient(90deg, #EC4899, #DB2777); }
body.show-bilge     #active-mode-banner { display: flex; background: linear-gradient(90deg, #0891B2, #06B6D4); }
body.show-yenge     #active-mode-banner { display: flex; background: linear-gradient(90deg, #65A30D, #84CC16); }
body.show-shortlist #active-mode-banner { display: flex; background: linear-gradient(90deg, #F59E0B, #FBBF24); color: #1F2937; }
.filter-counter {
  margin-left: auto;
  font-size: 11px; color: var(--ink-3); font-weight: 600;
}
.filter-counter strong { color: var(--ink); font-weight: 800; }

/* ===== MAIN LAYOUT ===== */
.layout {
  display: grid;
  grid-template-columns: 48% 52%;
  height: calc(100vh - 64px - 56px);
}
.info-panel.open ~ .filter-bar { top: auto; }

/* ===== MAP ===== */
.map-pane {
  position: sticky; top: calc(64px + 56px);
  height: calc(100vh - 64px - 56px);
  background: #E8EFF7;
  border-right: 1px solid var(--line);
  overflow: hidden;
}
#map { width: 100%; height: 100%; }
.map-overlay-top {
  position: absolute; top: 14px; left: 14px; right: 14px;
  display: flex; justify-content: space-between; align-items: flex-start;
  z-index: 500; pointer-events: none;
}
.map-badge {
  background: var(--white); border-radius: 10px;
  padding: 8px 12px;
  box-shadow: var(--shadow-md);
  border: 1px solid var(--line);
  pointer-events: auto;
}
.map-badge-label {
  font-size: 10px; color: var(--ink-3);
  text-transform: uppercase; letter-spacing: 0.06em; font-weight: 600;
}
.map-badge-val {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 13px; font-weight: 700; color: var(--ink);
  display: flex; align-items: center; gap: 6px;
  margin-top: 2px;
}
.map-badge-val::before {
  content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--red);
}
.map-legend {
  display: flex; flex-direction: column; gap: 4px;
}
.map-legend-row {
  display: flex; align-items: center; gap: 6px;
  font-size: 11px; color: var(--ink-2); font-weight: 600;
}
.legend-pin {
  width: 12px; height: 12px; border-radius: 50%;
  border: 2px solid var(--white);
  box-shadow: 0 1px 3px rgba(0,0,0,.2);
}
.legend-pin.champion { background: var(--denim); }
.legend-pin.strong   { background: var(--orange); }
.legend-pin.medium   { background: var(--sage); }
.legend-pin.bb1      { background: var(--red); }

/* Leaflet markers */
.pin {
  width: 30px; height: 30px;
  border-radius: 50% 50% 50% 0;
  transform: rotate(-45deg);
  border: 3px solid var(--white);
  box-shadow: 0 3px 8px rgba(0,0,0,.25);
  display: flex; align-items: center; justify-content: center;
  cursor: pointer;
  transition: all .15s;
}
.pin span {
  transform: rotate(45deg);
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 800; font-size: 11px; color: var(--white);
}
.pin.champion { background: var(--denim); }
.pin.strong   { background: var(--orange); }
.pin.medium   { background: var(--sage); }
.pin.neutral  { background: var(--ink-3); }
.pin.rejected { background: #94A3B8; opacity: 0.7; }
.pin.bb1 {
  background: var(--red);
  width: 34px; height: 34px;
  border-radius: 8px;
  transform: rotate(0);
}
.pin.bb1 span { transform: rotate(0); font-size: 10px; letter-spacing: 0.02em; }
/* Hover — kart üstüne gelince pin büyür + yumuşak pulse */
.pin.pin-hover {
  transform: rotate(-45deg) scale(1.55);
  box-shadow: 0 0 0 6px rgba(30,58,138,.18), 0 8px 20px rgba(0,0,0,.4);
  z-index: 998;
  transition: transform .15s cubic-bezier(.34,1.56,.64,1), box-shadow .15s ease;
}
/* Click — pin "seçili", kuvvetli halo + nabız */
.pin.active, .pin.pin-selected {
  transform: rotate(-45deg) scale(1.7);
  box-shadow: 0 0 0 8px rgba(234,88,12,.28), 0 0 0 14px rgba(234,88,12,.12), 0 10px 24px rgba(0,0,0,.45);
  z-index: 1000;
  animation: pinPulse 1.4s ease-in-out infinite;
}
@keyframes pinPulse {
  0%, 100% { box-shadow: 0 0 0 8px rgba(234,88,12,.28), 0 0 0 14px rgba(234,88,12,.12), 0 10px 24px rgba(0,0,0,.45); }
  50%      { box-shadow: 0 0 0 12px rgba(234,88,12,.36), 0 0 0 22px rgba(234,88,12,.16), 0 12px 28px rgba(0,0,0,.5); }
}
.pin.bb1.pin-hover { transform: scale(1.3); }
.pin.bb1.active, .pin.bb1.pin-selected { transform: scale(1.45); animation: none; }
/* Focus mode — bir pin seçildiğinde diğerleri sönükleşir */
body.map-focus .pin:not(.pin-selected):not(.pin-hover):not(.bb1) {
  opacity: 0.22;
  filter: grayscale(0.6);
  transition: opacity .25s ease, filter .25s ease;
}
/* Multi-listing pin — aynı bina koordinatında N ilan tek pin paylaşır */
.pin.pin-multi { width: 36px; height: 36px; }
.pin.pin-multi span { font-size: 13px; font-weight: 800; }
.pin.pin-multi.champion { box-shadow: 0 4px 12px rgba(30,58,138,.45), 0 0 0 3px rgba(30,58,138,.18); }
.pin.pin-multi.strong   { box-shadow: 0 4px 12px rgba(234,88,12,.45), 0 0 0 3px rgba(234,88,12,.18); }
.pin.pin-multi.medium   { box-shadow: 0 4px 12px rgba(107,127,92,.45), 0 0 0 3px rgba(107,127,92,.18); }

/* Multi-listing popup — pin tıklanınca bina ilanları listesi */
.multi-listing-popup .leaflet-popup-content-wrapper { padding: 0 !important; border-radius: 12px !important; }
.multi-listing-popup .leaflet-popup-content { margin: 0 !important; min-width: 320px; }
.mp-title { padding: 12px 16px; background: var(--denim); color: var(--white); font-weight: 700; font-size: 13px; border-radius: 12px 12px 0 0; }
.mp-list { max-height: 280px; overflow-y: auto; }
.mp-item { display: grid; grid-template-columns: 36px 1fr auto auto; gap: 10px; align-items: center; padding: 9px 14px; border-bottom: 1px solid var(--line); text-decoration: none; color: var(--ink); font-size: 12px; transition: background .12s; }
.mp-item:hover { background: #F0F4FB; }
.mp-item:last-child { border-bottom: none; }
.mp-idx { font-weight: 800; color: var(--denim); font-size: 11px; }
.mp-name { font-weight: 600; color: var(--ink); }
.mp-price { color: var(--ink-3); font-weight: 600; font-size: 11px; }
.mp-score { background: var(--denim); color: var(--white); padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700; }

/* Cluster popup — tıklayınca aynı koordda 15 ilan listelenir */
.cluster-list-popup .leaflet-popup-content-wrapper { padding: 0 !important; border-radius: 12px !important; }
.cluster-list-popup .leaflet-popup-content { margin: 0 !important; min-width: 320px; }
.cluster-popup-title { padding: 12px 16px; background: var(--denim); color: var(--white); font-weight: 700; font-size: 13px; border-radius: 12px 12px 0 0; }
.cluster-popup-list { max-height: 280px; overflow-y: auto; }
.cluster-popup-item { display: grid; grid-template-columns: 36px 1fr auto auto; gap: 10px; align-items: center; padding: 9px 14px; border-bottom: 1px solid var(--line); text-decoration: none; color: var(--ink); font-size: 12px; transition: background .12s; }
.cluster-popup-item:hover { background: #F0F4FB; color: var(--denim); }
.cluster-popup-item:last-child { border-bottom: none; }
.cpi-idx { font-weight: 800; color: var(--denim); font-size: 11px; }
.cpi-name { font-weight: 600; color: var(--ink); }
.cpi-price { color: var(--ink-3); font-weight: 600; font-size: 11px; }
.cpi-score { background: var(--denim); color: var(--white); padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700; }

/* Marker cluster pin — aynı koordinat overlapping yerine grup badge */
.pin-cluster {
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%; color: var(--white);
  font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 800;
  border: 3px solid var(--white);
  box-shadow: 0 4px 12px rgba(0,0,0,.3);
  cursor: pointer;
  transition: transform .15s ease;
}
.pin-cluster:hover { transform: scale(1.08); }
.pin-cluster-sm { width: 36px; height: 36px; background: var(--denim); font-size: 13px; }
.pin-cluster-md { width: 44px; height: 44px; background: var(--orange); font-size: 14px; }
.pin-cluster-lg { width: 52px; height: 52px; background: var(--red); font-size: 15px; box-shadow: 0 0 0 6px rgba(220,38,38,.18), 0 4px 12px rgba(0,0,0,.3); }

/* Kart hover state — kart üzerinde de görsel ipucu */
.card:hover {
  box-shadow: 0 0 0 2px var(--denim), 0 6px 18px rgba(30,58,138,.18);
  transform: translateY(-1px);
  transition: transform .12s ease, box-shadow .12s ease;
}

/* ===== LIST PANE ===== */
.list-pane {
  overflow-y: auto;
  background: var(--bg);
  padding: 18px 22px 56px;
}
.list-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 14px;
  padding: 0;
}
.list-title {
  font-size: 18px; font-weight: 700; color: var(--ink);
  display: flex; align-items: baseline; gap: 10px;
}
.list-title em {
  font-style: normal;
  font-family: 'Karla', sans-serif;
  font-size: 12px; font-weight: 500; color: var(--ink-3);
}
.toolbar-toggles {
  display: flex; gap: 6px; align-items: center; flex-wrap: wrap;
  margin-bottom: 12px;
}

/* ===== CARD ===== */
.card {
  background: var(--white);
  border: 1px solid var(--line);
  border-radius: 10px;
  overflow: hidden;
  display: grid;
  grid-template-columns: 220px 1fr 260px;
  min-height: 220px;
  /* Performans: viewport dışı kartları browser skip eder — 4333 kart için kritik */
  content-visibility: auto;
  contain-intrinsic-size: auto 220px;
  margin-bottom: 12px;
  transition: all .18s;
  position: relative;
}
.card:hover {
  border-color: var(--ink-4);
  box-shadow: var(--shadow-md);
  transform: translateY(-1px);
}
.card.highlighted {
  border-color: var(--denim);
  box-shadow: 0 0 0 3px var(--denim-soft), var(--shadow-md);
}
.card[data-segment="en-guclu"] { border-left: 4px solid var(--denim); }
.card[data-segment="guclu"]    { border-left: 4px solid var(--orange); }
.card[data-segment="orta-iyi"] { border-left: 4px solid var(--sage); }
.card[data-segment="orta"]     { border-left: 4px solid var(--gold); }
.card[data-segment="zayif"]    { border-left: 4px solid #EAB308; }
.card[data-segment="elendi"]   { border-left: 4px solid var(--red); }
.card[data-segment="bilgi-yetersiz"] { border-left: 4px solid var(--ink-4); }
.card[data-segment="yeni-bina"] { border-left: 4px solid #6366F1; }
.segment-badge.yeni-bina { background: #EEF2FF; color: #4338CA; border: 1px solid #C7D2FE; }
.manuel-pill { display:inline-flex; align-items:center; gap:4px; padding:2px 8px; font-size:11px; font-weight:600; border-radius:6px; background:#FEF3C7; color:#92400E; border:1px solid #FCD34D; white-space:nowrap; }
/* Sadece duplicate gizleme + box-shadow göstergeleri. Filter/gizleme JS applyFiltersAndSort
   içinde inline style ile yapılır (eski body.show-X .card display:none CSS kuralları kaldırıldı —
   yeni persona-state class'larıyla uyuşmuyordu, kartı 2 farklı aksiyona işaretleyince çakışıyordu). */
.card.dup-hidden { display: none !important; }
.card.act-humeyra-eledi, .card.act-oguz-eledi, .card.act-bilge-eledi, .card.act-sena-eledi { opacity: 0.85; }
.card.act-kararsiz, .card.act-humeyra-kararsiz, .card.act-oguz-kararsiz, .card.act-bilge-kararsiz, .card.act-sena-kararsiz { box-shadow: 0 0 0 2px rgba(202, 138, 4, .25); }
.card.act-shortlist, .card.act-humeyra-shortlist, .card.act-oguz-shortlist, .card.act-bilge-shortlist, .card.act-sena-shortlist { box-shadow: 0 0 0 2px rgba(245, 158, 11, .3); }
.card.act-hum-favori, .card.act-humeyra-begendi, .card.act-oguz-begendi { box-shadow: 0 0 0 2px rgba(190, 24, 93, .3); }
.card.act-bilge-begendi { box-shadow: 0 0 0 2px rgba(8, 145, 178, .3); }
.card.act-yenge-begendi, .card.act-sena-begendi { box-shadow: 0 0 0 2px rgba(101, 163, 13, .3); }

/* User action banner — sağ üst köşede, foto+info üst kenarına yapışık, taşma yok */
.card-user-banner {
  position: absolute; top: 0; right: 0;
  font-size: 9px; font-weight: 700;
  padding: 3px 9px; border-radius: 0 9px 0 9px;
  color: var(--white);
  letter-spacing: 0.04em; text-transform: uppercase;
  z-index: 6;
  box-shadow: 0 2px 4px rgba(0,0,0,.15);
  white-space: nowrap;
}
.uab-eleme { background: #991B1B; }
.uab-kararsiz { background: #CA8A04; }
.uab-shortlist { background: var(--gold); }
.uab-hum-fav { background: linear-gradient(135deg, #EC4899, var(--pink)); }
.uab-bilge { background: linear-gradient(135deg, #0891B2, #06B6D4); }
.uab-yenge { background: linear-gradient(135deg, #65A30D, #84CC16); }

/* ===== GALLERY ===== */
.gallery {
  position: relative;
  background: #1a1a1a;
  overflow: hidden;
}
.gallery-track {
  display: flex;
  width: 100%; height: 100%;
  transition: transform .35s ease;
}
.gallery-slide {
  min-width: 100%; height: 100%;
  background-size: cover;
  background-position: center;
  background-repeat: no-repeat;
  background-color: #2a2a2a;
}
.gallery-arrow {
  position: absolute; top: 50%; transform: translateY(-50%);
  width: 28px; height: 28px;
  background: rgba(255,255,255,.92);
  border: none; border-radius: 50%;
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  opacity: 0; transition: opacity .15s, background .15s;
  color: var(--ink);
  box-shadow: 0 2px 6px rgba(0,0,0,.2);
  z-index: 5;
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 800; font-size: 14px;
}
.gallery-arrow.prev { left: 6px; }
.gallery-arrow.next { right: 6px; }
.gallery:hover .gallery-arrow { opacity: 1; }
.gallery-arrow:hover { background: var(--white); }
.gallery-dots {
  position: absolute; bottom: 8px; left: 50%; transform: translateX(-50%);
  display: flex; gap: 4px;
  z-index: 5;
}
.gallery-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: rgba(255,255,255,.5);
  cursor: pointer; transition: all .15s;
}
.gallery-dot.active { background: var(--white); width: 16px; border-radius: 3px; }
.gallery-counter {
  position: absolute; top: 8px; right: 8px;
  background: rgba(15,23,42,.78);
  color: var(--white);
  font-size: 10px; font-weight: 700;
  padding: 3px 7px; border-radius: 4px;
  letter-spacing: 0.04em;
  z-index: 5;
}
.gallery-segment {
  position: absolute; top: 8px; left: 8px;
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 9px; font-weight: 800;
  letter-spacing: 0.06em; text-transform: uppercase;
  padding: 4px 7px; border-radius: 4px;
  z-index: 5;
  color: var(--white);
  box-shadow: 0 2px 4px rgba(0,0,0,.25);
}
.gallery-segment.en-guclu { background: var(--denim); }
.gallery-segment.guclu    { background: var(--orange); }
.gallery-segment.orta-iyi { background: var(--sage); }
.gallery-segment.orta     { background: var(--gold); }
.gallery-segment.zayif    { background: #EAB308; }
.gallery-segment.elendi   { background: var(--red); }
.gallery-segment.bilgi-yetersiz { background: var(--ink-3); }
.gallery-segment.dikkat   { background: #EAB308; }
.gallery-fullscreen-btn {
  position: absolute; bottom: 8px; right: 8px;
  width: 26px; height: 26px;
  background: rgba(15,23,42,.6);
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  color: var(--white); cursor: pointer; z-index: 5;
  font-size: 12px;
  border: none;
}
.gallery-fullscreen-btn:hover { background: rgba(15,23,42,.9); }

/* ===== INFO ===== */
.info {
  padding: 10px 14px 10px 14px;
  display: flex; flex-direction: column;
  min-width: 0;
  position: relative;
}
.info-head {
  display: flex; align-items: center; gap: 6px;
  margin-bottom: 2px;
  flex-wrap: wrap;
}
.info-community {
  font-size: 10px; color: var(--ink-3); font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.06em;
}
.info-link {
  font-size: 10px; font-weight: 700; color: var(--denim);
  background: var(--denim-soft); padding: 2px 7px;
  border-radius: 4px; border: 1px solid rgba(30,58,138,.18);
  text-transform: uppercase; letter-spacing: 0.04em;
}
.info-link:hover { background: #D8E1F2; }
.furnishing-tag {
  font-size: 9px; font-weight: 700;
  padding: 2px 6px; border-radius: 4px;
  text-transform: uppercase; letter-spacing: 0.04em;
}
.tag-furnished   { background: #EEEDFE; color: #3C3489; }
.tag-unfurnished { background: var(--orange-soft); color: #7A3E0B; }
.tag-partial     { background: #FEF3CD; color: #7A5C0B; }
.info-title {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 15px; font-weight: 700; color: var(--ink);
  margin-bottom: 4px;
  overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
  display: flex; align-items: center; gap: 6px;
}
.info-title .map-cb {
  width: 13px; height: 13px;
  accent-color: var(--orange);
  cursor: pointer;
  flex-shrink: 0;
}
.info-title .title-text {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.info-specs {
  display: flex; align-items: center; gap: 8px;
  font-size: 11.5px; color: var(--ink-2); font-weight: 600;
  margin-bottom: 4px;
  flex-wrap: wrap;
}
.info-specs .sep { color: var(--line); font-weight: 400; }
.info-specs .score {
  font-family: 'Plus Jakarta Sans', sans-serif;
  background: var(--denim-soft); color: var(--denim);
  padding: 2px 7px; border-radius: 4px;
  font-size: 10.5px; font-weight: 800;
  cursor: help;
}
.info-distances {
  display: flex; gap: 12px;
  font-size: 11px; color: var(--ink-2); font-weight: 600;
  margin-bottom: 4px;
  padding: 4px 0;
  border-top: 1px dashed var(--line-2);
  border-bottom: 1px dashed var(--line-2);
  flex-wrap: wrap;
}
.info-distances strong {
  color: var(--ink); font-weight: 700;
  font-family: 'Plus Jakarta Sans', sans-serif;
}
.info-distances .dist-warn { color: #92400E; }
.info-distances .dist-marina { color: var(--orange); }
.info-amenities {
  display: flex; gap: 4px;
  margin-bottom: 4px;
  flex-wrap: wrap;
  align-items: center;
}
.info-amenity {
  font-size: 11px;
  display: inline-flex; align-items: center; gap: 3px;
  color: var(--ink-2);
}
.info-amenity.has { color: var(--sage); }
.info-amenity i { font-size: 13px; }
.info-summary {
  font-size: 11.5px; color: var(--ink-3);
  line-height: 1.35;
  overflow: hidden; text-overflow: ellipsis;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  margin-top: auto;
}
.info-summary em { font-style: italic; }

.chiller-pill {
  display: inline-flex; align-items: center; gap: 4px;
  background: #ECFDF5; color: #065F46;
  font-size: 10px; font-weight: 700;
  padding: 2px 7px; border-radius: 4px;
  border: 1px solid rgba(6,95,70,.2);
  text-transform: uppercase; letter-spacing: 0.04em;
}
.quality-banner {
  background: var(--red-soft); color: #7F1D1D;
  font-size: 10.5px; font-weight: 700;
  padding: 4px 10px; border-radius: 4px;
  display: flex; align-items: center; gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 4px;
  border: 1px solid rgba(220,38,38,.2);
}
.quality-banner i { color: var(--red); }
.quality-banner .qfail-chip {
  background: rgba(220,38,38,.1);
  padding: 1px 6px; border-radius: 3px; font-size: 10px;
}

.duplicate-banner {
  font-size: 10.5px; font-weight: 600;
  padding: 4px 10px; border-radius: 4px;
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  cursor: pointer; margin-bottom: 4px;
  flex-wrap: wrap;
}
.duplicate-banner.dup-strong { background: var(--red-soft); color: #991B1B; border: 1px solid rgba(153,27,27,.25); }
.duplicate-banner.dup-medium { background: var(--gold-soft); color: #92400E; border: 1px solid rgba(146,64,14,.25); }
.duplicate-banner.dup-weak   { background: #F1F5F9; color: #475569; border: 1px solid rgba(71,85,105,.2); cursor: default; }
.duplicate-banner .dup-toggle { font-size: 10px; opacity: 0.85; font-weight: 500; }

/* ===== PRICE + ACTIONS (right column) ===== */
.side {
  padding: 10px 10px 10px 8px;
  border-left: 1px solid var(--line-2);
  display: flex; flex-direction: column;
  justify-content: space-between;
  gap: 8px;
}
.price-block {
  text-align: right;
}
.price-aed {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 16px; font-weight: 800; color: var(--ink);
  letter-spacing: -0.02em;
  line-height: 1.1;
}
.price-aed em {
  font-style: normal;
  font-size: 9px; font-weight: 600; color: var(--ink-3);
  margin-left: 2px;
}
.price-usd {
  font-size: 10px; color: var(--ink-3); font-weight: 600;
  margin-top: 2px;
}
/* Key tags — Chiller / Gym / Pet izinli (kart üstünde belirgin) */
.key-tag {
  display: inline-flex; align-items: center; gap: 3px;
  padding: 3px 8px; border-radius: 999px;
  font-size: 10.5px; font-weight: 700;
  letter-spacing: 0.01em;
  border: 1.5px solid;
}
.kt-chiller { background: #ECFEFF; color: #0E7490; border-color: #67E8F9; }
.kt-gym     { background: #FEF3C7; color: #92400E; border-color: #FCD34D; }
.kt-pets    { background: #FCE7F3; color: #9F1239; border-color: #F9A8D4; }

/* Source tags — kart üstünde 3 kaynaktan birini gösterir */
.source-tag {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 10.5px; font-weight: 800;
  padding: 3px 9px; border-radius: 99px;
  border: 1.5px solid; letter-spacing: 0.04em;
  text-transform: uppercase;
}
.src-pf       { background: #DBEAFE; color: #1E3A8A; border-color: #60A5FA; }
.src-bayut    { background: #FFEDD5; color: #9A3412; border-color: #FB923C; }
.src-dubizzle { background: #F3E8FF; color: #6B21A8; border-color: #C084FC; }

/* Quick points — 2026-06-11 (kart boş alanı, research'ten kısa pointer) */
.quick-points {
  display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 6px;
}
.qp-chip {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11px; font-weight: 600;
  padding: 4px 9px; border-radius: 6px;
  border: 1px solid; line-height: 1.2;
}
.qp-good   { background: #DCFCE7; color: #166534; border-color: #86EFAC; }
.qp-bad    { background: #FEE2E2; color: #991B1B; border-color: #FCA5A5; }
.qp-strong { background: #DBEAFE; color: #1E3A8A; border-color: #93C5FD; }

/* Developer pill — 2026-06-11 eklendi (Emaar/DAMAC/Sobha rozeti) */
.dev-pill {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 10.5px; font-weight: 800;
  padding: 3px 9px; border-radius: 99px;
  border: 1.5px solid; letter-spacing: 0.02em;
}
/* Premium dev'ler — renkli (her biri kendine özel marka rengi) */
.dev-emaar          { background: #DCFCE7; color: #166534; border-color: #4ADE80; }
.dev-damac          { background: #FECACA; color: #991B1B; border-color: #F87171; }
.dev-nakheel        { background: #DBEAFE; color: #1E3A8A; border-color: #3B82F6; }
.dev-select-group   { background: #EDE9FE; color: #5B21B6; border-color: #A78BFA; }
.dev-sobha          { background: #FED7AA; color: #9A3412; border-color: #FB923C; }
.dev-meraas         { background: #FCE7F3; color: #9D174D; border-color: #F472B6; }
.dev-dubai-properties { background: #FEF3C7; color: #92400E; border-color: #FBBF24; }
.dev-azizi          { background: #CCFBF1; color: #115E59; border-color: #2DD4BF; }
.dev-ellington      { background: #E0E7FF; color: #3730A3; border-color: #818CF8; }
.dev-binghatti      { background: #FAE8FF; color: #6B21A8; border-color: #D946EF; }
/* Other (Premium olmayan, gri) */
.dev-other          { background: #F3F4F6; color: #4B5563; border-color: #D1D5DB; }


/* Skor + fiyat yan yana — skor solda BÜYÜK, fiyat sağda */
.score-price-row {
  display: grid; grid-template-columns: auto 1fr; gap: 10px;
  align-items: center;
  padding-bottom: 8px; margin-bottom: 6px;
  border-bottom: 1px solid var(--line-2);
}
.score-big-wrap {
  display: flex; flex-direction: column; align-items: center;
  padding: 4px 8px;
  background: linear-gradient(135deg, #EFF3FB 0%, #DBE7EF 100%);
  border-radius: 8px;
  border: 1px solid #BFD1E5;
  min-width: 64px;
}
.score-big {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 800; font-size: 24px; line-height: 1;
  color: var(--denim);
  letter-spacing: -0.04em;
}
.score-big small { font-size: 11px; color: var(--ink-3); font-weight: 600; letter-spacing: 0; }
.score-tier-lbl {
  font-size: 8px; font-weight: 800; color: var(--denim);
  letter-spacing: 0.06em; text-transform: uppercase;
  margin-top: 2px;
  text-align: center;
}
.price-stack { text-align: right; }

.price-monthly {
  font-size: 11px; color: var(--ink-2); font-weight: 700;
  margin-top: 4px;
  padding: 4px 8px;
  background: #F0F4FB;
  border: 1px solid #C7DEF0;
  border-radius: 6px;
  display: block !important;     /* her zaman görünür — inline-block taşma olabiliyordu */
  width: 100%;
  text-align: center;
  box-sizing: border-box;
}
.price-monthly em {
  font-style: normal;
  color: var(--ink-3); font-weight: 500;
  font-size: 9px;
  margin-left: 3px;
}
.price-meta {
  font-size: 9px; color: var(--ink-3); font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.04em;
  margin-top: 4px;
  padding-top: 4px;
  border-top: 1px solid var(--line-2);
}
.price-meta strong { color: var(--ink); font-weight: 800; }

.actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
}
.act {
  width: 100%;
  min-height: 30px;
  padding: 4px 6px 4px 6px;
  border: 1px solid var(--line);
  background: var(--white);
  border-radius: 6px;
  cursor: pointer;
  display: flex; align-items: center; justify-content: flex-start;
  gap: 5px;
  transition: all .12s;
  color: var(--ink-2);
  font-family: inherit;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.1;
  text-align: left;
  letter-spacing: 0.01em;
  position: relative;
  white-space: nowrap;
  overflow: hidden;
}
.act .act-ico { font-size: 14px; flex-shrink: 0; }
.act .act-lbl { font-size: 10.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; flex: 1; }
.act:hover { transform: translateY(-1px); }
.act:disabled { opacity: 0.5; cursor: wait; }
.act-hum-eledi:hover, .act-hum-eledi.active { background: #991B1B; color: var(--white); border-color: #991B1B; }
.act-oguz-eledi:hover, .act-oguz-eledi.active { background: #991B1B; color: var(--white); border-color: #991B1B; }
.act-kararsiz:hover, .act-kararsiz.active { background: #CA8A04; color: var(--white); border-color: #CA8A04; }
.act-shortlist:hover, .act-shortlist.active { background: var(--gold); color: var(--white); border-color: var(--gold); }
.act-humfav:hover, .act-humfav.active { background: linear-gradient(135deg, #EC4899, var(--pink)); color: var(--white); border-color: var(--pink); }
.act-bilge:hover, .act-bilge.active { background: linear-gradient(135deg, #0891B2, #06B6D4); color: var(--white); border-color: #0891B2; }
.act-bilge-kararsiz:hover, .act-bilge-kararsiz.active { background: linear-gradient(135deg, #0E7490, #CA8A04); color: var(--white); border-color: #0891B2; }
.act-yenge:hover, .act-yenge.active { background: linear-gradient(135deg, #65A30D, #84CC16); color: var(--white); border-color: #65A30D; }
.act-sena-kararsiz:hover, .act-sena-kararsiz.active { background: linear-gradient(135deg, #4D7C0F, #CA8A04); color: var(--white); border-color: #65A30D; }
.act-notes:hover, .act-notes.has-notes { background: var(--denim); color: var(--white); border-color: var(--denim); }
.act-photos:hover { background: #065F46; color: var(--white); border-color: #065F46; }
.act-detail:hover, .act-detail.open { background: var(--orange); color: var(--white); border-color: var(--orange); }
.act .notes-count {
  position: absolute; top: -3px; right: -3px;
  background: var(--red); color: var(--white);
  font-size: 9px; font-weight: 700;
  padding: 1px 4px; border-radius: 99px;
  min-width: 14px; line-height: 1.3;
}
.act:not(.has-notes) .notes-count { display: none; }
.act-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; }

/* ===== EXPANDED DETAIL ===== */
.card-detail {
  grid-column: 1 / -1;
  background: var(--bg);
  border-top: 1px solid var(--line);
  padding: 14px 16px;
  display: none;
}
.card-detail.open { display: block; }
.rec-box {
  background: #FFFBEB; border-left: 3px solid var(--gold);
  padding: 10px 12px; border-radius: 6px;
  font-size: 12px; color: var(--ink-2); line-height: 1.55;
  white-space: pre-wrap;
  margin-bottom: 10px;
}
.rec-box-header {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 11px; font-weight: 700; color: #92400E;
  margin-bottom: 6px;
  text-transform: uppercase; letter-spacing: 0.04em;
}
.criteria-grid {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;
  margin-bottom: 10px;
}
.crit-cell {
  background: var(--white); border: 1px solid var(--line);
  border-radius: 6px; padding: 7px 9px;
  border-left: 3px solid transparent;
}
.crit-cell.good { border-left-color: var(--sage); background: var(--sage-soft); }
.crit-cell.mid  { border-left-color: var(--gold); background: var(--gold-soft); }
.crit-cell.bad  { border-left-color: var(--red); background: var(--red-soft); }
.crit-cell.no   { border-left-color: var(--ink-4); background: var(--bg); }
.crit-label {
  font-size: 10px; color: var(--ink-3); font-weight: 600;
  display: flex; align-items: center; gap: 4px; margin-bottom: 2px;
}
.crit-value {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 13px; font-weight: 700; color: var(--ink);
  display: flex; justify-content: space-between; align-items: center;
}
.crit-conf {
  font-size: 9px; font-weight: 600;
  padding: 1px 5px; border-radius: 3px;
}
.crit-conf.conf-high { background: var(--sage-soft); color: #2E4A1F; }
.crit-conf.conf-med  { background: var(--gold-soft); color: #633806; }
.crit-conf.conf-low  { background: var(--red-soft); color: #791F1F; }
.flag-row {
  display: flex; flex-direction: column; gap: 4px;
}
.flag {
  font-size: 11.5px; padding: 6px 10px; border-radius: 6px;
  display: flex; gap: 6px; align-items: flex-start;
  line-height: 1.5;
}
.flag-red   { background: var(--red-soft); color: #791F1F; }
.flag-green { background: var(--sage-soft); color: #2E4A1F; }

/* ===== EMPTY ===== */
.page-empty {
  padding: 64px 24px;
  text-align: center;
  color: var(--ink-3);
}
.page-empty h2 {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 18px; color: var(--ink); margin-bottom: 6px;
}

/* ===== Leaflet popup ===== */
.leaflet-control-attribution { font-size: 9px !important; background: rgba(255,255,255,.8) !important; }
.leaflet-popup-content-wrapper { border-radius: 10px !important; box-shadow: var(--shadow-lg) !important; padding: 4px !important; }
.leaflet-popup-content { margin: 10px 12px !important; font-family: 'Karla', sans-serif !important; font-size: 12px !important; }
.popup-title { font-family: 'Plus Jakarta Sans', sans-serif; font-weight: 700; font-size: 13px; color: var(--ink); margin-bottom: 4px; }
.popup-meta { color: var(--ink-3); font-weight: 600; }
.popup-price { font-family: 'Plus Jakarta Sans', sans-serif; color: var(--denim); font-weight: 800; font-size: 12px; margin-top: 4px; }

/* ===== Modals ===== */
.modal-backdrop {
  display: none; position: fixed; top: 0; left: 0;
  width: 100%; height: 100%;
  background: rgba(15,23,42,.55); z-index: 2000;
  align-items: center; justify-content: center;
}
.modal-backdrop.visible { display: flex; }
.modal-box {
  background: var(--white); border-radius: 12px;
  padding: 22px;
  max-width: 460px; width: 92%;
  box-shadow: var(--shadow-lg);
}
.modal-title {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 16px; font-weight: 700; color: var(--ink);
  margin-bottom: 14px;
}
.modal-input {
  width: 100%; box-sizing: border-box;
  padding: 10px 12px;
  border: 1px solid var(--line); border-radius: 8px;
  font-size: 13px; font-family: inherit;
  resize: vertical; min-height: 70px;
}
.modal-input:focus { outline: none; border-color: var(--denim); }
.modal-actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 14px; }
.modal-btn {
  font-family: inherit; font-size: 13px; font-weight: 600;
  padding: 8px 16px; border-radius: 8px;
  border: 1px solid var(--line); background: var(--white);
  cursor: pointer; color: var(--ink-2);
}
.modal-btn:hover { border-color: var(--ink-3); }
.modal-btn.primary { background: var(--denim); color: var(--white); border-color: var(--denim); }
.modal-btn.primary:hover { background: var(--denim-dark); }
.modal-btn.danger { background: var(--red); color: var(--white); border-color: var(--red); }

/* Photo gallery modal */
.gallery-modal-box {
  background: #0a0a0a; color: var(--white);
  padding: 16px;
  max-width: 95vw; width: 1000px;
  max-height: 92vh; overflow-y: auto;
  border-radius: 12px;
  position: relative;
}
.gallery-modal-title {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-size: 14px; font-weight: 600; color: var(--white);
  margin-bottom: 12px;
  padding-right: 50px;
}
.gallery-modal-close-x {
  position: absolute; top: 12px; right: 12px;
  width: 36px; height: 36px;
  border-radius: 50%;
  background: rgba(255,255,255,.1);
  border: 1px solid rgba(255,255,255,.25);
  color: var(--white);
  font-size: 22px; line-height: 1;
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  z-index: 2010;
}
.gallery-modal-close-x:hover { background: var(--red); border-color: var(--red); }
.gallery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 8px;
}
.gallery-grid img {
  width: 100%; height: 160px; object-fit: cover;
  border-radius: 6px; cursor: pointer;
  background: #2a2a2a;
  transition: transform .15s, opacity .15s;
}
.gallery-grid img:hover { transform: scale(1.02); opacity: 0.85; }

.gallery-lightbox {
  display: none; position: fixed; top: 0; left: 0;
  width: 100%; height: 100%;
  background: rgba(0,0,0,.96); z-index: 3000;
  align-items: center; justify-content: center;
  user-select: none;
}
.gallery-lightbox.visible { display: flex; }
.gallery-lightbox img { max-width: 92vw; max-height: 88vh; object-fit: contain; }
.gallery-lightbox-close {
  position: absolute; top: 16px; right: 24px;
  background: rgba(255,255,255,.15); color: var(--white);
  border: 1px solid rgba(255,255,255,.3);
  width: 44px; height: 44px; border-radius: 50%;
  font-size: 24px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  z-index: 3010;
}
.gallery-lightbox-nav {
  position: absolute; top: 50%; transform: translateY(-50%);
  background: rgba(255,255,255,.12); color: var(--white);
  border: 1px solid rgba(255,255,255,.25);
  width: 54px; height: 54px; border-radius: 50%;
  font-size: 28px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  z-index: 3010;
}
.gallery-lightbox-nav.prev { left: 16px; }
.gallery-lightbox-nav.next { right: 16px; }
.gallery-lightbox-counter {
  position: absolute; bottom: 16px; left: 50%; transform: translateX(-50%);
  color: var(--white); background: rgba(0,0,0,.6);
  padding: 6px 14px; border-radius: 20px;
  font-size: 13px; font-weight: 500;
  z-index: 3010;
}

/* Notes modal */
.notes-list { max-height: 320px; overflow-y: auto; margin-bottom: 12px; }
.note-item {
  background: var(--bg); border-radius: 8px;
  padding: 10px 12px; margin-bottom: 6px;
  font-size: 12.5px;
  border-left: 3px solid;
}
.note-item.note-humeyra { border-left-color: #EC4899; background: var(--pink-soft); }
.note-item.note-oguz    { border-left-color: #3B82F6; background: #EFF6FF; }
.note-item.note-bilge   { border-left-color: #0891B2; background: #ECFEFF; }
.note-item.note-sena    { border-left-color: #65A30D; background: #F7FEE7; }
.note-author {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 700; font-size: 11px;
  margin-bottom: 4px;
  display: flex; justify-content: space-between; align-items: center;
}
.note-text { line-height: 1.5; color: var(--ink); white-space: pre-wrap; }
.note-meta { font-size: 10px; color: var(--ink-3); font-weight: 500; }
.note-delete {
  background: none; border: none; color: var(--red);
  cursor: pointer; padding: 2px 6px; font-size: 14px;
}
.note-author-select {
  width: 100%; padding: 8px 10px;
  border: 1px solid var(--line); border-radius: 8px;
  margin-bottom: 8px; font-size: 12px; font-family: inherit;
}

/* ===== RESPONSIVE ===== */
@media (max-width: 1100px) {
  .topbar-stats { display: none; }
}
@media (max-width: 900px) {
  .layout {
    grid-template-columns: 1fr;
    height: auto;
  }
  .map-pane {
    position: relative; top: 0;
    height: 280px;
    border-right: none;
    border-bottom: 1px solid var(--line);
  }
  .list-pane { padding: 14px; }
  .card {
    grid-template-columns: 140px 1fr;
    min-height: 140px;
  }
  .gallery { grid-row: span 2; }
  .gallery-segment { font-size: 8px; }
  .side {
    grid-column: 2;
    border-left: none;
    border-top: 1px solid var(--line-2);
    padding: 8px 12px;
    flex-direction: row; align-items: center;
    gap: 12px;
  }
  .price-block { text-align: left; flex: 1; }
  .price-block .price-aed { font-size: 15px; }
  .actions { width: 168px; flex-shrink: 0; }
  .topbar { padding: 0 14px; gap: 10px; }
  .filter-bar {
    padding: 10px 14px;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px 12px;
  }
  .filter-counter { font-size: 11px; }
  .info { padding: 8px 12px; }
  .info-title { font-size: 13px; }
  .card-user-banner { left: 148px; }
}

/* ===== MOBILE (≤640px) — 2026-06-11 Oğuz: "kullanılmıyor mobilde" ===== */
@media (max-width: 640px) {
  /* Topbar kompakt */
  .topbar { padding: 0 10px; gap: 6px; height: 56px; }
  .brand { font-size: 14px; gap: 7px; }
  .brand-mark { width: 26px; height: 26px; font-size: 12px; }
  .brand-sub { display: none; }
  .topbar-stats { display: none; }
  .info-btn-top { font-size: 11px; padding: 6px 9px; }
  .info-btn-top i { margin-right: 2px; }

  /* Filter bar: 2 sütun, kompakt */
  .filter-bar {
    grid-template-columns: 1fr 1fr;
    gap: 8px 10px;
    padding: 10px 12px;
    top: 56px;
  }
  .filter-label { font-size: 9px; }
  .filter-bar select { font-size: 11px; padding: 6px 22px 6px 8px; }
  .price-slider-vals { font-size: 9px; }
  .filter-counter { font-size: 10px; padding-top: 2px; }

  /* Harita pane yüksek değil — 200px */
  .map-pane { height: 200px; }

  /* Liste pane padding düş */
  .list-pane { padding: 10px; }

  /* KART — dikey stack (foto üstte tam genişlik, info ortada, side panel altta) */
  .card {
    grid-template-columns: 1fr;
    grid-template-rows: auto auto auto;
    min-height: auto;
  }
  .gallery {
    grid-row: 1; grid-column: 1;
    height: 200px; width: 100%;
    border-radius: 8px 8px 0 0;
  }
  .gallery-slide { background-size: cover; background-position: center; }
  .info {
    grid-row: 2; grid-column: 1;
    padding: 10px 12px;
  }
  .info-title { font-size: 14px; line-height: 1.3; }
  .info-head {
    flex-wrap: wrap;
    gap: 5px;
  }
  .source-tag, .dev-pill, .furnishing-tag, .chiller-pill {
    font-size: 9.5px; padding: 2px 7px;
  }
  .info-specs { font-size: 12px; gap: 4px; flex-wrap: wrap; }
  .info-distances { font-size: 11px; flex-wrap: wrap; gap: 6px; }
  .info-distances span { white-space: nowrap; }
  .quick-points { gap: 4px; margin: 6px 0 4px; }
  .qp-chip { font-size: 10px; padding: 3px 7px; }
  .info-summary { font-size: 11.5px; line-height: 1.35; }

  /* Side panel altta tam genişlik */
  .side {
    grid-row: 3; grid-column: 1;
    border-top: 1px solid var(--line-2);
    border-left: none;
    padding: 10px 12px;
    flex-direction: column; align-items: stretch;
    gap: 8px;
  }
  .price-block { text-align: center; }
  .score-price-row { grid-template-columns: auto 1fr; gap: 8px; }
  .price-aed { font-size: 16px; }
  .score-big { font-size: 22px; }

  /* AKSİYON BUTONLARI: 3 sütun grid, kompakt */
  .actions {
    display: grid !important;
    grid-template-columns: repeat(3, 1fr) !important;
    gap: 5px !important;
    width: 100% !important;
  }
  .action-btn {
    font-size: 10px !important;
    padding: 6px 4px !important;
    gap: 3px !important;
    min-height: 32px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .action-btn i { font-size: 12px !important; }

  /* Card user banner gizle (kart üstünde) */
  .card-user-banner { display: none; }

  /* Quality banner + duplicate banner kompakt */
  .quality-banner, .duplicate-banner {
    font-size: 10.5px; padding: 5px 8px;
  }
  .qfail-chip { font-size: 9.5px; padding: 2px 5px; }

  /* Info-panel açıkken padding küçük */
  .info-panel { padding: 14px 14px 8px; }
  .info-panel h3 { font-size: 12px; }
  .info-panel p, .info-panel li { font-size: 11.5px; }

  /* Toolbar-toggles (Elenenler/Kararsız/persona) — yatay scroll */
  .toolbar-toggles {
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    flex-wrap: nowrap;
    padding-bottom: 4px;
  }
  .filter-toggle {
    flex-shrink: 0;
    font-size: 11px;
    padding: 6px 10px;
  }

  /* Menü dropdown */
  .menu-dropdown { right: 8px; width: calc(100vw - 16px); max-width: 320px; }
}
</style>
</head>
<body>
'''


def render_card(l: dict, idx: int) -> str:
    """Idealista stili kart — 220×140 foto carousel + info + 100px aksiyon kolonu."""
    rejected = not l["must_have_check"]["all_passed"]
    quality_rejected = l.get("quality_rejected", False)
    quality_fails = l.get("quality_fails", [])
    amen = l["amenities"]
    has_chiller = amen["chiller_free"]
    furnishing_key = l.get("furnishing") or "unknown"

    # Segment
    auto_seg = l.get("auto_segment") or {}
    if auto_seg.get("segment"):
        seg_key, seg_label = segment_label_from_auto(auto_seg["segment"])
        seg_evidence = auto_seg.get("evidence") or 0
        seg_agg = auto_seg.get("aggregate")
        agg_str = f"{seg_agg:.2f}" if seg_agg is not None else "?"
        seg_title = f"Algoritma: aggregate={agg_str}, evidence={seg_evidence}"
    else:
        seg_key, seg_label = parse_segment(l.get("recommendation"))
        seg_title = "Recommendation üzerinden segment"

    if not seg_key:
        seg_key = "neutral"
        seg_label = ""

    # Quality banner (kalite eleyici)
    quality_banner = ""
    if quality_rejected:
        fail_chips = "".join(
            f'<span class="qfail-chip">{esc(f["label"])}</span>'
            for f in quality_fails
        )
        quality_banner = f'<div class="quality-banner"><i class="ti ti-ban"></i><strong>ELENDİ</strong>{fail_chips}</div>'

    # Duplicate banner
    duplicate_banner = ""
    dup_gid = l.get("duplicate_group_id")
    dup_strength = l.get("duplicate_strength")
    dup_count = l.get("duplicate_count", 0)
    if dup_gid and dup_count >= 2:
        if dup_strength == "STRONG":
            dup_label = f"🔄 AYNI DAİRE — {dup_count} ilan"
            dup_cls = "dup-strong"
            dup_hint = '<span class="dup-toggle">tıkla</span>'
        elif dup_strength == "MEDIUM":
            dup_label = f"🔄 Aynı daire olabilir — {dup_count} ilan"
            dup_cls = "dup-medium"
            dup_hint = '<span class="dup-toggle">tıkla</span>'
        else:
            dup_label = f"⚠️ Aynı binada {dup_count} ilan"
            dup_cls = "dup-weak"
            dup_hint = ''
        duplicate_banner = f'<div class="duplicate-banner {dup_cls}" data-dup-group="{esc(dup_gid)}" data-dup-strength="{esc(dup_strength)}">{dup_label}{dup_hint}</div>'

    # Furnishing tag
    furn_tag = ""
    if furnishing_key == "furnished":
        furn_tag = '<span class="furnishing-tag tag-furnished">Eşyalı</span>'
    elif furnishing_key == "unfurnished":
        furn_tag = '<span class="furnishing-tag tag-unfurnished">Boş</span>'
    elif furnishing_key == "partial":
        furn_tag = '<span class="furnishing-tag tag-partial">Yarı</span>'

    chiller_pill = '<span class="chiller-pill" title="Yıllık ~10-18k AED tasarruf">❄ CHILLER FREE</span>' if has_chiller else ""

    # Developer pill (Emaar/DAMAC vs)
    dev_pill = developer_pill_html(
        l.get("developer_raw") or "",
        l.get("year_completed"),
        l.get("is_premium_dev", False),
    )

    # 2026-06-12 Oğuz: "Manuel araştırma gerekli" rozeti (evidence < 3 / yeni veya yorumu az)
    manuel_research_pill = (
        '<span class="manuel-pill" title="Bina için yeterli sakin yorumu yok — geziye gitmeden önce manuel kontrol önerilir">🔍 Manuel araştırma</span>'
        if l.get("manuel_research_needed") else ""
    )

    # Source tag (PropertyFinder / Bayut / Dubizzle)
    src = (l.get("source") or "propertyfinder").lower()
    if src == "bayut":
        source_tag = '<span class="source-tag src-bayut" title="Bayut.com kaynağı">🟧 Bayut</span>'
    elif src == "dubizzle":
        source_tag = '<span class="source-tag src-dubizzle" title="Dubizzle.com kaynağı">🟪 Dubizzle</span>'
    else:
        source_tag = '<span class="source-tag src-pf" title="PropertyFinder.ae kaynağı">🟦 PF</span>'

    # Foto galerisi - mevcut + carousel
    images = l.get("images") or []
    img_count = len(images)
    CAROUSEL_MAX = 5
    if images:
        slides = "".join(f'<div class="gallery-slide" style="background-image:url({esc(u)})"></div>' for u in images[:CAROUSEL_MAX])
        carousel_n = min(img_count, CAROUSEL_MAX)
        dots = "".join(f'<span class="gallery-dot {"active" if i==0 else ""}" data-i="{i}"></span>' for i in range(carousel_n))
        counter = f'<span class="gallery-counter">1/{carousel_n}{"+" if img_count > CAROUSEL_MAX else ""}</span>'
        full_btn = f'<button class="gallery-fullscreen-btn" data-act="photos" type="button" title="Tüm fotoğrafları aç"><i class="ti ti-arrows-maximize"></i></button>'
        arrows = '<button class="gallery-arrow prev" type="button" aria-label="Önceki">‹</button><button class="gallery-arrow next" type="button" aria-label="Sonraki">›</button>'
    else:
        slides = '<div class="gallery-slide"></div>'
        dots = ''
        counter = ''
        full_btn = ''
        arrows = ''

    gallery_segment_html = ""
    if seg_key and seg_key != "neutral":
        gallery_segment_html = f'<span class="gallery-segment {seg_key}" title="{esc(seg_title)}">{seg_label}</span>'

    # Distances
    real_d = l.get("real_distance_to_bb1")
    real_d_marina = l.get("real_distance_to_marina")
    dist_html = ""
    if real_d and real_d.get("driving_km") is not None:
        drive_km = real_d.get("driving_km")
        drive_min = real_d.get("driving_min")
        walk_km = real_d.get("walking_km")
        walk_min = real_d.get("walking_min")
        walk_part = f' · <strong>🚶{walk_km}km</strong>/{walk_min}dk' if walk_km else ''
        dist_html = f'<span>BB1 <strong>🚗{drive_km}km</strong>/{drive_min}dk{walk_part}</span>'
        if real_d_marina and real_d_marina.get("driving_km") is not None:
            m_km = real_d_marina.get("driving_km")
            m_min = real_d_marina.get("driving_min")
            m_wk = real_d_marina.get("walking_km")
            m_wm = real_d_marina.get("walking_min")
            m_walk_part = f' · <strong>🚶{m_wk}km</strong>/{m_wm}dk' if m_wk else ''
            dist_html += f'<span class="dist-marina">Marina <strong>🚗{m_km}km</strong>/{m_min}dk{m_walk_part}</span>'
    else:
        # Kuş uçuşu fallback'i kaldırıldı (kullanıcı isteği — uydurma/yanıltıcı).
        # OSRM/OSM cache yoksa hiç gösterme, "Mesafe henüz hesaplanmadı" yaz.
        dist_html = '<span class="dist-warn" title="OSRM gerçek yol mesafesi henüz hesaplanmadı (cron pipeline\'da hesaplanacak)">Mesafe henüz hesaplanmadı</span>'

    # Amenities mini-icons
    amen_icons = []
    if amen.get("pets_allowed"): amen_icons.append('<span class="info-amenity has" title="Pet izinli"><i class="ti ti-paw"></i></span>')
    pool_yes = amen.get("pool") or amen.get("shared_pool") or amen.get("private_pool")
    if pool_yes: amen_icons.append('<span class="info-amenity has" title="Havuz"><i class="ti ti-pool"></i></span>')
    if amen.get("gym"): amen_icons.append('<span class="info-amenity has" title="Spor salonu"><i class="ti ti-barbell"></i></span>')
    if amen.get("covered_parking"): amen_icons.append('<span class="info-amenity has" title="Kapalı otopark"><i class="ti ti-parking"></i></span>')
    if amen.get("concierge"): amen_icons.append('<span class="info-amenity has" title="Resepsiyon"><i class="ti ti-bell"></i></span>')
    if amen.get("security_24_7"): amen_icons.append('<span class="info-amenity has" title="7/24 Güvenlik"><i class="ti ti-shield-check"></i></span>')
    if amen.get("balcony"): amen_icons.append('<span class="info-amenity has" title="Balkon"><i class="ti ti-window"></i></span>')
    if amen.get("view_of_water"): amen_icons.append('<span class="info-amenity has" title="Su manzarası"><i class="ti ti-wave-square"></i></span>')
    if amen.get("kitchen_appliances"): amen_icons.append('<span class="info-amenity has" title="Beyaz eşya"><i class="ti ti-tools-kitchen-2"></i></span>')
    if amen.get("built_in_wardrobes"): amen_icons.append('<span class="info-amenity has" title="Gömme dolap"><i class="ti ti-hanger"></i></span>')
    amen_icons_html = "".join(amen_icons[:8])

    # Summary (research özet veya building name)
    rec_text = l.get("recommendation") or ""
    if rec_text:
        # ilk satırın altındaki bilgilendirme satırını al
        rec_lines = rec_text.strip().split("\n")
        summary_text = ""
        # 2026-06-12 Oğuz: bütçe yazılarını atla (eski 90k bütçeden)
        BUDGET_BAD = ("bütçe", "butce", "90.000", "90,000", "≤90", "bütçeniz", "bütçenin")
        for line in rec_lines[1:8]:
            line = line.strip()
            if not line or line.startswith(("📋","⚠️","🏢","💰","🚗","🔍","•")):
                continue
            if any(b in line.lower() for b in BUDGET_BAD):
                continue
            summary_text = line
            break
        if not summary_text and len(rec_lines) > 1:
            for line in rec_lines[1:8]:
                if not any(b in line.lower() for b in BUDGET_BAD):
                    summary_text = line[:120]
                    break
    else:
        summary_text = ""
    if not summary_text:
        # Fallback: description ilk 100 char
        desc = l.get("description_full") or ""
        if desc:
            summary_text = desc.replace("\n", " ").strip()[:130]
    summary_html = f'<p class="info-summary">"{esc(summary_text)}"</p>' if summary_text else ''

    # Hızlı yönler — research flags + scores'tan mini chip listesi (boş alanı doldurmak için)
    # 2026-06-11 Oğuz: "yorumlardan kısa pointer ekleyelim"
    quick_chips = []
    research_flags = l.get("flags") or []
    # 2026-06-12 Oğuz: bütçe flag'lerini filtrele (eski 90k bütçeden kalma, artık 160k)
    BUDGET_BAD_KEYWORDS = ("bütçe", "butce", "90.000", "90,000", "≤90", "ucretsiz değil")
    def _is_budget_flag(f):
        t = (f.get("title") or "").lower() + " " + (f.get("body") or "").lower()
        return any(k in t for k in BUDGET_BAD_KEYWORDS)
    green_flags = [f for f in research_flags if f.get("kind") == "green" and not _is_budget_flag(f)][:3]
    red_flags = [f for f in research_flags if f.get("kind") == "red" and not _is_budget_flag(f)][:2]
    for gf in green_flags:
        title = (gf.get("title") or "")[:32]
        body = (gf.get("body") or "")[:200]
        if title:
            quick_chips.append(f'<span class="qp-chip qp-good" title="{esc(body)}">✓ {esc(title)}</span>')
    for rf in red_flags:
        title = (rf.get("title") or "")[:32]
        body = (rf.get("body") or "")[:200]
        if title:
            quick_chips.append(f'<span class="qp-chip qp-bad" title="{esc(body)}">⚠ {esc(title)}</span>')
    # Score 5 olan dimension'ları ek chip olarak
    rscores = l.get("research_scores") or {}
    dim_labels = {
        "parking": "🚗 Otopark iyi", "pets": "🐱 Kedi/köpek izinli", "smell_pest": "✨ Temiz/kokusuz",
        "courier": "📦 Resepsiyon iyi", "liveliness": "🎉 Canlı bölge", "demographics": "👨‍👩‍👧 Aile dostu",
    }
    strong_dims = []
    for dim, label in dim_labels.items():
        d = rscores.get(dim) or {}
        if (d.get("val") or 0) >= 5 and len(quick_chips) < 6:
            strong_dims.append(f'<span class="qp-chip qp-strong" title="Sakinler 5/5 verdi ({dim})">{label}</span>')
    quick_chips.extend(strong_dims[:2])
    quick_points_html = f'<div class="quick-points">{"".join(quick_chips)}</div>' if quick_chips else ''

    # Specs
    size_str = f"{l['size_m2']}m²" if l.get("size_m2") else "—"
    bath_str = f"{int(l['bathrooms'])} banyo" if l.get("bathrouns") or l.get("bathrooms") else "—"
    bath_str = f"{int(l['bathrooms'])} banyo" if l.get("bathrooms") else "—"
    br_val = l.get("bedrooms")
    if br_val == 0 or br_val is None:
        br_str = "Studio"
        br_attr = "0"
    else:
        br_str = f"{br_val} BR"
        br_attr = str(br_val)

    # Score tooltip
    scores_mean = l.get('scores_mean')
    pf_mean = l.get('pf_mean')
    agg = l.get('aggregate')
    scores_str = f"{scores_mean:.2f}" if scores_mean is not None else "—"
    pf_str = f"{pf_mean:.2f}" if pf_mean is not None else "—"
    agg_str = f"{agg:.2f}" if agg is not None else "—"
    null_note = f", {l['criteria_null_count']} kriter veri yok" if l.get('criteria_null_count') else ""
    penalty_note = f" · -{l['penalty']} penalty" if l.get('penalty') else ""
    # Research yoksa total_score_50 None → "?" göster, kullanıcı "3/50" diye yanılmasın
    if l.get('total_score_50') is None:
        score_val = "?"
        score_tooltip = "Bina araştırması yapılmadı — skor verilemiyor. Auto-research kuyrukta."
        score_display = "?"
        score_suffix = "/50"
    else:
        score_val = int(round(l['total_score_50']))
        score_tooltip = (
            f"Aggregate=0.6×{scores_str} (6 score) + 0.4×{pf_str} (PF) = {agg_str}×10 = {l.get('base_50',0):.1f} "
            f"+ amenity {l.get('amenity_score',0)}/5{penalty_note}. "
            f"{l.get('criteria_scored_count',0)}/6 kriter{null_note}. Final {l['total_score_50']:.1f}/50."
        )
        score_display = str(score_val)
        score_suffix = "/50"

    # Data attrs
    lid = l["listing_id"]
    community_key = (l.get("community") or "").lower()
    building_name_clean = l.get("building_name") or ""
    size_val = l.get("size_m2") or 0
    drive_min_val = 999
    if real_d and real_d.get("driving_min") is not None:
        drive_min_val = real_d["driving_min"]
    elif l.get("distance", {}).get("work_km_birdseye"):
        drive_min_val = round(l["distance"]["work_km_birdseye"] * 2)
    marina_min_val = 9999
    if real_d_marina and real_d_marina.get("driving_min") is not None:
        marina_min_val = real_d_marina["driving_min"]
    elif l.get("distance", {}).get("marina_km_birdseye"):
        marina_min_val = round(l["distance"]["marina_km_birdseye"] * 2)
    pets_attr = "yes" if amen.get("pets_allowed") else "no"
    chiller_attr = "yes" if amen.get("chiller_free") else "no"
    period_attr = esc(l.get("price_period") or "yearly")
    gym_attr = "yes" if amen.get("gym") else "no"
    quality_rejected_attr = "1" if quality_rejected else "0"
    dup_gid_attr = l.get("duplicate_group_id") or ""
    dup_strength_attr = l.get("duplicate_strength") or ""

    # Images global IMAGES tablosunda — data attribute yok (HTML boyut optimization)

    # Flags + criteria grid (in expanded detail)
    flag_html = ""
    for f in l.get("flags", []):
        icon = "ti-check" if f["kind"] == "green" else "ti-alert-triangle"
        src = f.get("source", "")
        src_html = f' <em style="font-size:10px; opacity:.7;">({esc(src)})</em>' if src else ""
        flag_html += f'<div class="flag flag-{f["kind"]}"><i class="ti {icon}"></i><span><strong>{esc(f["title"])}:</strong> {esc(f["body"])}{src_html}</span></div>'

    crit_grid = render_criteria_grid(l.get("research_scores"))

    rec_box = ""
    if l.get("recommendation"):
        rec_box = f'<div class="rec-box"><div class="rec-box-header"><i class="ti ti-bulb"></i> Önerim</div>{esc(l["recommendation"])}</div>'

    return f'''<article class="card" data-listing-id="{lid}" data-segment="{seg_key}" data-community="{esc(community_key)}" data-building-name="{esc(building_name_clean)}" data-size="{size_val}" data-bedrooms="{br_attr}" data-drive-min="{drive_min_val}" data-marina-min="{marina_min_val}" data-furnishing="{esc(furnishing_key)}" data-pets="{pets_attr}" data-gym="{gym_attr}" data-chiller="{chiller_attr}" data-source="{l.get('source') or 'propertyfinder'}" data-period="{period_attr}" data-quality-rejected="{quality_rejected_attr}" data-dup-group="{esc(dup_gid_attr)}" data-dup-strength="{esc(dup_strength_attr)}" data-price="{l.get('price_aed_yearly', 0)}" data-score="{score_val}" data-developer="{esc(l.get('developer_norm') or 'unknown')}" data-premium-dev="{1 if l.get('is_premium_dev') else 0}" data-manuel-research="{1 if l.get('manuel_research_needed') else 0}">
  <div class="gallery" data-photos="{min(img_count, CAROUSEL_MAX)}">
    <div class="gallery-track" style="transform:translateX(0%)">{slides}</div>
    {gallery_segment_html}
    {counter}
    {arrows}
    {full_btn}
    <div class="gallery-dots">{dots}</div>
  </div>
  <div class="info">
    <div class="info-head">
      <span class="info-community">{esc(l.get("community") or "—")}</span>
      <a class="info-link" href="{esc(l.get("listing_url") or "#")}" target="_blank" rel="noopener" title="İlanı aç">↗ İlanı aç</a>
      {source_tag}
      {dev_pill}
      {manuel_research_pill}
      {furn_tag}
      {chiller_pill}
      {('<span class="key-tag kt-chiller" title="Soğutma (chiller) ücretsiz — yıllık ~10-18k AED tasarruf">❄️ Soğutma ücretsiz</span>' if (l.get('amenities') or {}).get('chiller_free') else '')}
      {('<span class="key-tag kt-gym" title="Spor salonu var">🏋️ Spor salonu</span>' if (l.get('amenities') or {}).get('gym') else '')}
      {('<span class="key-tag kt-pets" title="Pet izinli (kedi/köpek)">🐾 Pet izinli</span>' if (l.get('amenities') or {}).get('pets_allowed') else '')}
    </div>
    {quality_banner}
    {duplicate_banner}
    <h3 class="info-title">
      <input type="checkbox" class="map-cb" data-listing-id="{lid}" title="Haritada vurgula">
      <span class="title-text">#{idx} · {esc(building_name_clean) or "—"}</span>
    </h3>
    <div class="info-specs">
      <span><strong>{size_str}</strong></span>
      <span class="sep">·</span>
      <span>{br_str}</span>
      <span class="sep">·</span>
      <span>{bath_str}</span>
      <span class="sep">·</span>
      <span class="score" title="{esc(score_tooltip)}">{score_display}{score_suffix}</span>
    </div>
    <div class="info-distances">{dist_html}</div>
    <div class="info-amenities">{amen_icons_html}</div>
    {quick_points_html}
    {summary_html}
  </div>
  <div class="side">
    <div class="price-block">
      <div class="score-price-row">
        <div class="score-big-wrap" title="{esc(score_tooltip)}">
          <div class="score-big">{score_display}<small>{score_suffix}</small></div>
          <div class="score-tier-lbl">{esc(seg_label) if seg_label else 'SKOR'}</div>
        </div>
        <div class="price-stack">
          <div class="price-aed">{fmt_aed(l.get('price_aed_yearly'))} <em>AED</em></div>
          <div class="price-usd">≈ {fmt_usd(l.get('price_aed_yearly'))}</div>
        </div>
      </div>
      {(lambda m: ('<div class="price-monthly">aylık ' + fmt_aed(m) + ' <em>AED</em> <em>· ≈ ' + fmt_usd(m) + '</em></div>') if m and m > 0 else '<div class="price-monthly" style="background:#FEE2E2;color:#991B1B;">Fiyat belirtilmemiş</div>')(l.get('price_aed_monthly') or ((l.get('price_aed_yearly') or 0) / 12 if l.get('price_aed_yearly') else 0))}
      <div class="price-meta">{esc(l.get('price_period') or 'yıllık')} · <strong>{l.get('payment_cheques') or '?'}</strong> çek</div>
    </div>
    <div class="actions">
      <button class="act act-hum-eledi" data-act="humeyra-eledi" type="button" title="Hümeyra eledi"><span class="act-ico">👎</span><span class="act-lbl">Hüm eledi</span></button>
      <button class="act act-oguz-eledi" data-act="oguz-eledi" type="button" title="Oğuz eledi"><span class="act-ico">👎</span><span class="act-lbl">Oğuz eledi</span></button>
      <button class="act act-kararsiz" data-act="kararsiz" type="button" title="Kararsız"><span class="act-ico">❓</span><span class="act-lbl">Kararsız</span></button>
      <button class="act act-shortlist" data-act="shortlist" type="button" title="Shortlist"><span class="act-ico">⭐</span><span class="act-lbl">Shortlist</span></button>
      <button class="act act-humfav" data-act="hum-favori" type="button" title="Hüm çok beğendi"><span class="act-ico">💖</span><span class="act-lbl">Hüm sevdi</span></button>
      <button class="act act-bilge" data-act="bilge-begendi" type="button" title="Bilge beğendi"><span class="act-ico">💎</span><span class="act-lbl">Bilge sevdi</span></button>
      <button class="act act-bilge-kararsiz" data-act="bilge-kararsiz" type="button" title="Bilge kararsız"><span class="act-ico">💎❓</span><span class="act-lbl">Bilge kararsız</span></button>
      <button class="act act-yenge" data-act="sena-begendi" type="button" title="Sena beğendi"><span class="act-ico">🌸</span><span class="act-lbl">Sena sevdi</span></button>
      <button class="act act-sena-kararsiz" data-act="sena-kararsiz" type="button" title="Sena kararsız"><span class="act-ico">🌸❓</span><span class="act-lbl">Sena kararsız</span></button>
      <button class="act act-notes" data-act="notes" type="button" title="Notlar"><span class="act-ico">📝</span><span class="act-lbl">Notlar</span><span class="notes-count">0</span></button>
      <button class="act act-photos" data-act="photos" type="button" title="Fotoğraflar"><span class="act-ico">📷</span><span class="act-lbl">Fotoğraflar</span></button>
      <button class="act act-detail" data-act="detail" type="button" title="Bina detayı"><span class="act-ico">🏢</span><span class="act-lbl">Detay</span></button>
    </div>
  </div>
  <div class="card-detail">
    {rec_box}
    {crit_grid}
    <div class="flag-row">{flag_html}</div>
  </div>
</article>'''


def render_criteria_grid(scores):
    """6-kriter grid (detay açıldığında görünür)."""
    if not scores:
        return '<div class="rec-box" style="background:var(--gold-soft); border-left-color:var(--gold);"><i class="ti ti-info-circle"></i> Bina yorumu araştırması henüz yapılmadı.</div>'

    crits = [
        ("ti-parking", "Otopark", "parking"),
        ("ti-paw", "Pet", "pets"),
        ("ti-bug", "Koku/böcek", "smell_pest"),
        ("ti-package", "Kurye", "courier"),
        ("ti-walk", "Canlılık", "liveliness"),
        ("ti-users", "Demografi", "demographics"),
    ]
    cells = []
    for icon, label, key in crits:
        c = scores.get(key, {"val": None, "conf": "no_data"})
        val = c.get("val")
        conf = c.get("conf", "no_data")
        if val is None:
            cells.append(f'<div class="crit-cell no"><div class="crit-label"><i class="ti {icon}"></i>{label}</div><div class="crit-value">—<span class="crit-conf" style="background:var(--line); color:var(--ink-3);">Veri yok</span></div></div>')
        else:
            cls = "good" if val >= 4 else ("bad" if val <= 2 else "mid")
            cells.append(f'<div class="crit-cell {cls}"><div class="crit-label"><i class="ti {icon}"></i>{label}</div><div class="crit-value">{val}/5<span class="crit-conf {conf_class(conf)}">{conf_label(conf)}</span></div></div>')
    return f'<div class="criteria-grid">{"".join(cells)}</div>'


ALLOWED_COMMUNITIES = {
    "dubai marina",
    "jumeirah beach residence",
    "jbr",
    "bluewaters",
    "bluewaters island",
    "jumeirah lake towers",
    "jlt",
    # 2026-06-11 ÇIKARILDI: business bay (14km), palm jumeirah (16km), al wasl (17km), downtown dubai (19km)
    "city walk",
    "jumeirah village circle",  # 2026-06-11 EKLENDİ (al wasl yerine, 6.4 km)
    "jvc",
}


def in_target_area(community):
    if not community:
        return False
    return community.lower() in ALLOWED_COMMUNITIES


AREA_DISPLAY = {
    "dubai marina": "Dubai Marina",
    "jumeirah beach residence": "JBR",
    "jbr": "JBR",
    "bluewaters": "Bluewaters",
    "bluewaters island": "Bluewaters Island",
    "jumeirah lake towers": "JLT (iş yeri)",
    "jlt": "JLT (iş yeri)",
    "city walk": "City Walk",
    "jumeirah village circle": "JVC",
    "jvc": "JVC",
}


def main():
    data = json.loads(PARSED.read_text())

    # Bayut için lokal foto override — Bayut CDN'i datacenter IP'lerinden 403,
    # lokal Claude tarafından indirilen jpeg'ler /data/bayut_photos/by-<lid>/NN.jpg
    # Caddy frontend/photos -> ../data/bayut_photos symlink ile serve eder.
    BAYUT_PHOTOS_DIR = Path("/home/borsa/projects/dubai-search/homes/data/bayut_photos")
    bayut_photo_hits = 0
    if BAYUT_PHOTOS_DIR.exists():
        for l in data["listings"]:
            if l.get("source") != "bayut":
                continue
            lid = l.get("listing_id", "")
            photo_dir = BAYUT_PHOTOS_DIR / lid
            if not photo_dir.exists():
                continue
            local_files = sorted(photo_dir.glob("*.jpg"))
            if not local_files:
                continue
            l["images"] = [f"photos/{lid}/{p.name}" for p in local_files]
            bayut_photo_hits += 1
        print(f"  📷 Bayut lokal foto override: {bayut_photo_hits} ilan")

    # data/active_status.json'a göre yayından kalkmış ilanları TAMAMEN AT.
    # check_active.py her pipeline'da update eder; "active": false → render dışı.
    active_status_file = Path("/home/borsa/projects/dubai-search/homes/data/active_status.json")
    inactive_lids: set[str] = set()
    if active_status_file.exists():
        try:
            st = json.loads(active_status_file.read_text())
            inactive_lids = {lid for lid, info in st.items() if info.get("active") is False}
        except (json.JSONDecodeError, OSError):
            pass
    if inactive_lids:
        print(f"  ⚠ Yayından kalkmış {len(inactive_lids)} ilan render edilmeyecek")

    in_area = [
        l for l in data["listings"]
        if in_target_area(l.get("community", "")) and l.get("listing_id") not in inactive_lids
    ]
    scored_all = [score_listing(l) for l in in_area]
    scored = [l for l in scored_all if l["must_have_check"]["all_passed"]]
    # None skoru en dipte (research'siz binalar) — None'u 0 sayar, ama sıralama amacıyla:
    scored.sort(key=lambda l: (
        l.get("quality_rejected", False),
        l.get("total_score_50") is None,  # None → True (dipte)
        -(l.get("total_score_50") or 0),
        l.get("price_aed_yearly") or 9e9,
    ))

    cards = "\n".join(render_card(l, i + 1) for i, l in enumerate(scored))

    # Global images table — listing_id → [urls]. HTML boyut optimizasyonu:
    # 4333 ilan × 8-30 foto × 80 char URL = onlarca MB. Tek JSON tablo, lookup ile çek.
    images_table = {str(l["listing_id"]): (l.get("images") or [])[:25] for l in scored}

    # Pins for map
    pins = []
    for i, l in enumerate(scored, 1):
        c = l.get("coordinates") or {}
        if c and c.get("lat") and c.get("lng"):
            seg_key = "neutral"
            auto_seg = l.get("auto_segment") or {}
            if auto_seg.get("segment"):
                sk, _ = segment_label_from_auto(auto_seg["segment"])
                seg_key = sk or "neutral"
            else:
                sk, _ = parse_segment(l.get("recommendation"))
                seg_key = sk or "neutral"
            # Pin color: map to champion/strong/medium/neutral/rejected
            if l.get("quality_rejected"):
                cls = "rejected"
            elif seg_key == "en-guclu":
                cls = "champion"
            elif seg_key == "guclu":
                cls = "strong"
            elif seg_key in ("orta-iyi", "orta"):
                cls = "medium"
            elif seg_key in ("elendi", "zayif"):
                cls = "rejected"
            else:
                cls = "neutral"
            pins.append({
                "idx": i,
                "listing_id": l["listing_id"],
                "lat": c["lat"], "lng": c["lng"],
                "name": l.get("building_name") or "—",
                "community": l.get("community") or "—",
                "price": fmt_aed(l.get("price_aed_yearly")),
                "score": l.get("total_score_50", 0),
                "cls": cls,
            })

    # Stats
    # "Araştırılmış" sayımı: research_scores VEYA developer dolu olanlar
    # (extract_from_reviews sadece dev/year ekleyenleri de say)
    researched_buildings = len({
        (l.get("community"), l.get("building_name"))
        for l in scored
        if l.get("research_scores") or (l.get("developer_raw") and l.get("developer_raw") != "DenedimAmaYok")
    })
    total_unique = len({(l.get("community"), l.get("building_name")) for l in scored})

    # Area dropdown
    from collections import Counter
    area_counts = Counter()
    for l in scored:
        c = (l.get("community") or "").lower().strip()
        if c:
            area_counts[c] += 1
    area_options = '<option value="all">Tüm bölgeler</option>'
    for community_key, cnt in sorted(area_counts.items(), key=lambda x: (-x[1], x[0])):
        display = AREA_DISPLAY.get(community_key, community_key.title())
        area_options += f'<option value="{community_key}">{display} ({cnt})</option>'

    # Last fetch — PF scrape_date, Bayut/Dubizzle last_external_merge ve listings.json mtime'dan en yenisini al
    # 2026-06-11 Oğuz: "08:21 yanlış, daha yeni bitirmedik mi" → en güncel tarihi göster
    from datetime import timedelta
    candidates = []
    try:
        sd = data["metadata"]["scrape_date"].replace("Z", "+00:00")
        candidates.append(datetime.fromisoformat(sd))
    except Exception:
        pass
    try:
        merge = data.get("last_external_merge")
        if merge:
            candidates.append(datetime.fromisoformat(str(merge).replace("Z", "+00:00")))
    except Exception:
        pass
    try:
        import os as _os
        candidates.append(datetime.fromtimestamp(_os.path.getmtime(PARSED), tz=timezone.utc))
    except Exception:
        pass
    if candidates:
        latest = max(candidates)
        last_fetch_str = latest.astimezone(timezone(timedelta(hours=3))).strftime("%d %b %Y · %H:%M") + " TR"
    else:
        last_fetch_str = "?"

    # Build HTML body
    body = f'''<header class="topbar">
  <div class="brand">
    <div class="brand-mark"><span>D</span></div>
    <div>
      Dubai Homes
      <div class="brand-sub">borsa beyin · housing</div>
    </div>
  </div>
  <div class="topbar-stats">
    <div class="topbar-stat">
      <span class="topbar-stat-label">Toplam aday</span>
      <span class="topbar-stat-val">{len(scored)} <em>ilan</em></span>
    </div>
    <div class="topbar-stat">
      <span class="topbar-stat-label">Araştırılmış</span>
      <span class="topbar-stat-val">{researched_buildings}<em>/{total_unique} bina</em></span>
    </div>
    <div class="topbar-stat">
      <span class="topbar-stat-label">Son veri</span>
      <span class="topbar-stat-val" style="font-size:12px;">{last_fetch_str}</span>
    </div>
  </div>
  <div class="topbar-spacer"></div>
  <button class="info-btn-top" id="info-toggle" type="button"><i class="ti ti-info-circle"></i> Nasıl çalışır?</button>
  <button class="menu-btn" id="menu-btn" aria-label="Menü" type="button">
    <span></span><span></span><span></span>
  </button>
  <div class="menu-dropdown" id="menu-dropdown">
    <div class="menu-item active" data-page="main">
      <span>Ana liste</span>
      <span class="menu-item-count" id="menu-count-main">{len(scored)}</span>
    </div>
    <a class="menu-item" href="/dubai-homes/shortlist/" data-page="shortlist">
      <span>⭐ Shortlist</span>
      <span class="menu-item-count" id="menu-count-shortlist">0</span>
    </a>
    <div class="menu-item" data-page="kararsiz">
      <span>🤔 Kararsız</span>
      <span class="menu-item-count" id="menu-count-kararsiz">0</span>
    </div>
    <div class="menu-item" data-page="elenenler">
      <span>👎 Elenenler</span>
      <span class="menu-item-count" id="menu-count-elenenler">0</span>
    </div>
    <div class="menu-item" data-page="humfav">
      <span>💖 Hüm favorileri</span>
      <span class="menu-item-count" id="menu-count-humfav">0</span>
    </div>
  </div>
</header>

<div class="info-panel" id="info-panel">
  <h3>İki katman: önce ön-filtre, sonra kalite araştırması</h3>
  <p><strong>1. Ön-filtre (PF/Bayut/Dubizzle JSON):</strong> bölge + m² + banyo + pet flag + fiyat + BR. Sadece sayısal kontrol — koku/böcek/güvenlik burada değerlendirilmez.</p>
  <p><strong>2. Kalite araştırması:</strong> her bina için Opus 4.8 + WebSearch + WebFetch ile PF reviews + Bayut + Dubizzle + Reddit/ExpatForum/TripAdvisor + developer resmi sayfa taranır. 6 kriter (Otopark / Pet / Koku-böcek / Kurye / Canlılık / Demografi) puanlanır.</p>

  <h3>Skor formülü (revize 2026-06-11)</h3>
  <p><strong>Final puan = Base + Amenity + Mesafe + Premium − Kalite cezası</strong> (üst sınır 50/50)</p>
  <ul>
    <li><strong>Base (0-50):</strong> Research 6 kriter ortalaması × 10 — sakin yorumları + developer sayfaları + forum tarama</li>
    <li><strong>Amenity bonus (0-5):</strong> Chiller free +3, Pool +1, Spor salonu +1</li>
    <li><strong>Premium developer (+3):</strong> Dubai pazarının köklü/lider 10 geliştiricisi:
      <ul style="margin:6px 0 0 0;">
        <li><strong>Hükümet bağlantılı (tier-1):</strong> Emaar (Burj Khalifa/Downtown) · Nakheel (Palm Jumeirah) · Meraas (Bluewaters/City Walk) · Dubai Properties (JBR)</li>
        <li><strong>Lüks özel sektör:</strong> DAMAC (en büyük özel) · Sobha Realty (lüks segment) · Select Group (Marina niche) · Ellington (butik lüks)</li>
        <li><strong>Büyüyen tier-2:</strong> Binghatti (JVC/BB) · Azizi (Al Furjan/Meydan)</li>
      </ul>
    </li>
    <li><strong>🆕 Yeni bina bonus (+3):</strong> Premium developer + verified yıl + kanıt &lt;3 — "yenilik iyidir" (Oğuz 2026-06-12). Premium +3 üzerine eklenir, toplam +6. Üst sınır 50/50.</li>
    <li><strong>Mesafe bonusu:</strong> BB1 yürüme ≤40dk → <span style="color:#16A34A">+2</span>; Marina dışı + Marina drive ≤35dk → ek <span style="color:#16A34A">+1</span></li>
    <li><strong>Mesafe cezası:</strong> BB1 drive >25dk → <span style="color:#DC2626">−2 + 🚗 UZAK</span>; Marina dışı + Marina drive >45dk → ek <span style="color:#DC2626">−1 + 🚗 Marina'dan uzak</span></li>
  </ul>

  <h3>Kalite eleyici (her biri −5 + ELENDİ tag)</h3>
  <ul>
    <li><strong>Koku/böcek ≤ 3</strong>: 3 kedi için sıfır tolerans</li>
    <li><strong>Pet ≤ 2</strong>: bina kuralı pet sorunlu</li>
    <li><strong>Otopark = 0</strong>: otopark yok</li>
    <li><strong>Kurye = 0</strong>: resepsiyon/lobi yok</li>
    <li><strong>2+ red flag</strong>: yangın/asansör/yapı kusuru</li>
  </ul>

  <h3>Research yoksa ne olur?</h3>
  <ul>
    <li><strong>Premium developer + research yok</strong> → default <strong>30/50</strong> (ön plana çıkar)</li>
    <li><strong>Diğer + research yok</strong> → <strong>?/50</strong> (sıralamada dipte, "BİLGİ YETERSİZ" tag)</li>
  </ul>

  <h3>Cap'ler (kanıt zayıfsa skor sınırı)</h3>
  <ul>
    <li>smell_pest = 4 + research'te koku red flag → max 35</li>
    <li>smell_pest = 4 normal → max 45</li>
    <li>Evidence az olan binalar skor ile cezalandırılmaz; <strong>🔍 "Manuel araştırma" rozeti</strong> + filtre ile işaretlenir. Kullanıcı geziye gitmeden önce manuel kontrol eder.</li>
  </ul>

  <h3>Segment etiketi (otomatik)</h3>
  <ul>
    <li>🏆 EN GÜÇLÜ (≥4.5 aggregate) · 🏆 GÜÇLÜ (≥4.0) · 🏷️ ORTA-İYİ (≥3.5) · 🏷️ ORTA (≥3.0) · ⚠️ ZAYIF (&lt;3.0) · 🆕 <strong>YENİ BİNA</strong> (premium dev + verified + kanıt &lt;3) · ℹ️ BİLGİ YETERSİZ · 🚨 ELENDİ</li>
    <li><strong>🆕 YENİ BİNA:</strong> Bina yeni veya yorum henüz oluşmamış. Geliştirici güvenli + yıl teyitli. Sıralamada dipte değil orta-üst pozisyonda. Skor kendi gerçek puanını korur.</li>
  </ul>

  <h3>Bölge kapsamı (mesafe filtresi 2026-06-11)</h3>
  <p>✅ Marina (4 km) · JBR (3 km) · Bluewaters (3 km) · JLT (iş yeri, 0 km) · City Walk (10 km) · JVC (6.4 km)</p>
  <p>❌ Çıkarıldı (uzak): Business Bay 14 km · Palm Jumeirah 16 km · Al Wasl 17 km · Downtown Dubai 19 km</p>
</div>

<div class="filter-bar">
  <div class="filter-group">
    <span class="filter-label">Fiyat (AED/yıl)</span>
    <div class="price-slider-wrap">
      <div class="price-slider-vals">
        <span id="price-min-val">30k</span>
        <span id="price-max-val">200k</span>
      </div>
      <div class="price-slider">
        <div class="price-slider-track" id="price-track"></div>
        <input type="range" id="f-price-min" min="30000" max="200000" step="5000" value="30000">
        <input type="range" id="f-price-max" min="30000" max="200000" step="5000" value="200000">
      </div>
    </div>
  </div>

  <div class="filter-group">
    <span class="filter-label">Bölge</span>
    <select id="f-area">{area_options}</select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Pet</span>
    <select id="f-pets">
      <option value="all">Hepsi</option>
      <option value="yes">İzinli</option>
      <option value="no">Belirtilmemiş</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Soğutma</span>
    <select id="f-chiller">
      <option value="all">Hepsi</option>
      <option value="yes">❄️ Ücretsiz</option>
      <option value="no">Dahil değil</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Spor salonu</span>
    <select id="f-gym">
      <option value="all">Hepsi</option>
      <option value="yes">🏋️ Var</option>
      <option value="no">Yok</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">BR</span>
    <select id="f-br">
      <option value="all">Hepsi</option>
      <option value="0">Studio</option>
      <option value="1">1 BR</option>
      <option value="2">2 BR</option>
      <option value="3">3 BR</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Kaynak</span>
    <select id="f-source">
      <option value="all">Hepsi</option>
      <option value="propertyfinder">🟦 PropertyFinder</option>
      <option value="bayut">🟧 Bayut</option>
      <option value="dubizzle">🟪 Dubizzle</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Ödeme</span>
    <select id="f-period">
      <option value="all">Hepsi</option>
      <option value="yearly">Yıllık</option>
      <option value="monthly">Aylık</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Eşya</span>
    <select id="f-furn">
      <option value="all">Hepsi</option>
      <option value="furnished">Eşyalı</option>
      <option value="unfurnished">Boş</option>
      <option value="partial">Yarı</option>
      <option value="unknown">Belirtilmemiş</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Geliştirici</span>
    <select id="f-developer">
      <option value="all">Hepsi</option>
      <option value="premium">⭐ Premium (Emaar/DAMAC/Sobha+)</option>
      <option value="emaar">⭐ Emaar</option>
      <option value="damac">⭐ DAMAC</option>
      <option value="nakheel">⭐ Nakheel</option>
      <option value="sobha">⭐ Sobha</option>
      <option value="meraas">⭐ Meraas</option>
      <option value="select group">⭐ Select Group</option>
      <option value="binghatti">⭐ Binghatti</option>
      <option value="ellington">⭐ Ellington</option>
      <option value="azizi">⭐ Azizi</option>
      <option value="dubai properties">⭐ Dubai Properties</option>
      <option value="other">🏗 Diğer</option>
      <option value="unknown">❓ Bilinmiyor</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Manuel araştırma</span>
    <select id="f-manuel">
      <option value="all">Hepsi</option>
      <option value="yes">🔍 Sadece gerekli olanlar</option>
      <option value="no">Gerekli olmayanlar</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Segment</span>
    <select id="f-segment">
      <option value="all">Hepsi</option>
      <option value="en-guclu">🏆 EN GÜÇLÜ</option>
      <option value="guclu">🏆 GÜÇLÜ</option>
      <option value="orta-iyi">🏷️ ORTA-İYİ</option>
      <option value="orta">🏷️ ORTA</option>
      <option value="yeni-bina">🆕 YENİ BİNA</option>
      <option value="zayif">⚠️ ZAYIF</option>
      <option value="elendi">🚨 ELENDİ</option>
      <option value="bilgi-yetersiz">ℹ️ BİLGİ YETERSİZ</option>
    </select>
  </div>

  <div class="filter-group">
    <span class="filter-label">Sırala</span>
    <select id="f-sort">
      <option value="score-desc" selected>Skor ↓</option>
      <option value="score-asc">Skor ↑</option>
      <option value="price-asc">Fiyat ↑</option>
      <option value="price-desc">Fiyat ↓</option>
      <option value="size-desc">m² ↓</option>
      <option value="size-asc">m² ↑</option>
      <option value="bb1">BB1 mesafe</option>
      <option value="marina">Marina mesafe</option>
      <option value="name">İsim A→Z</option>
    </select>
  </div>

  <span class="filter-counter"><strong id="visible-count">{len(scored)}</strong> / {len(scored)} ilan</span>
</div>

<main class="layout">
  <section class="map-pane">
    <div id="map"></div>
    <div class="map-overlay-top">
      <div class="map-badge">
        <div class="map-badge-label">Referans</div>
        <div class="map-badge-val">BB1 — Mazaya (JLT)</div>
      </div>
      <div class="map-badge map-legend">
        <div class="map-legend-row"><span class="legend-pin champion"></span> EN GÜÇLÜ</div>
        <div class="map-legend-row"><span class="legend-pin strong"></span> GÜÇLÜ</div>
        <div class="map-legend-row"><span class="legend-pin medium"></span> ORTA</div>
        <div class="map-legend-row"><span class="legend-pin bb1"></span> BB1 (iş)</div>
      </div>
    </div>
  </section>

  <section class="list-pane" id="list-pane">
    <div class="toolbar-toggles">
      <button class="filter-toggle" id="toggle-elenenler" type="button">
        <i class="ti ti-eye"></i> Elenenler <span class="badge-c" id="cnt-elenenler">0</span>
      </button>
      <button class="filter-toggle" id="toggle-kararsiz" type="button">
        <i class="ti ti-help"></i> Kararsız <span class="badge-c" id="cnt-kararsiz">0</span>
      </button>
      <button class="filter-toggle" id="toggle-humfav" type="button">
        💖 Hüm favorileri <span class="badge-c" id="cnt-humfav">0</span>
      </button>
      <button class="filter-toggle" id="toggle-bilge" type="button">
        💎 Bilge favorileri <span class="badge-c" id="cnt-bilge">0</span>
      </button>
      <button class="filter-toggle" id="toggle-yenge" type="button">
        🌸 Sena favorileri <span class="badge-c" id="cnt-yenge">0</span>
      </button>
      <button class="filter-toggle" id="toggle-bskararsiz" type="button">
        💎🌸 Bilge/Sena kararsız <span class="badge-c" id="cnt-bskararsiz">0</span>
      </button>
      <button class="filter-toggle" id="toggle-shortlist" type="button">
        ⭐ Shortlist <span class="badge-c" id="cnt-shortlist">0</span>
      </button>
      <button class="filter-toggle" id="refresh-actions" type="button" title="Sunucudan güncel durumu çek">
        <i class="ti ti-refresh"></i>
      </button>
      <button class="clear-filter-btn" id="clear-mode-btn" type="button" title="Aktif filtreyi kapat ve tüm ilanlara dön">
        ✕ Tüm listeye dön
      </button>
    </div>

    <div class="list-header">
      <div class="list-title" id="list-header-title">İlanlar <em>· Marina, JBR, Bluewaters</em></div>
    </div>

    <div class="active-mode-banner" id="active-mode-banner">
      <span id="active-mode-label">Aktif filtre</span>
      <span style="opacity:.85; font-size:12px; font-weight:600;">— sadece bu kategorideki ilanlar görünür</span>
    </div>

    <div id="cards-container">{cards}</div>

    <div class="page-empty" id="empty-page" style="display:none">
      <h2>Hiç ilan eşleşmedi</h2>
      <p>Filtreyi gevşetip tekrar dene.</p>
    </div>
  </section>
</main>

<!-- ===== MODALS ===== -->
<div id="action-modal" class="modal-backdrop">
  <div class="modal-box">
    <div class="modal-title" id="modal-title">Neden eledin?</div>
    <textarea class="modal-input" id="modal-reason" placeholder="Opsiyonel — sebep (boş bırakabilirsin)"></textarea>
    <div class="modal-actions">
      <button class="modal-btn" id="modal-cancel" type="button">İptal</button>
      <button class="modal-btn danger" id="modal-confirm" type="button">Onayla</button>
    </div>
  </div>
</div>

<div id="gallery-modal" class="modal-backdrop">
  <div class="modal-box gallery-modal-box">
    <button class="gallery-modal-close-x" id="gallery-close" type="button" title="Kapat (Esc)">×</button>
    <div class="gallery-modal-title" id="gallery-modal-title-text">Fotoğraflar</div>
    <div class="gallery-grid" id="gallery-grid"></div>
  </div>
</div>

<div id="gallery-lightbox" class="gallery-lightbox">
  <button class="gallery-lightbox-close" id="gallery-lightbox-close" type="button" title="Kapat (Esc)">×</button>
  <button class="gallery-lightbox-nav prev" id="gallery-lightbox-prev" type="button">‹</button>
  <img id="gallery-lightbox-img" src="" alt="">
  <button class="gallery-lightbox-nav next" id="gallery-lightbox-next" type="button">›</button>
  <div class="gallery-lightbox-counter" id="gallery-lightbox-counter">1 / 1</div>
</div>

<div id="notes-modal" class="modal-backdrop">
  <div class="modal-box">
    <div class="modal-title">📝 Notlar — <span id="notes-modal-building">…</span></div>
    <div class="notes-list" id="notes-list"></div>
    <div>
      <select class="note-author-select" id="note-author">
        <option value="humeyra">💗 Hümeyra olarak ekle</option>
        <option value="oguz">💙 Oğuz olarak ekle</option>
        <option value="bilge">💎 Bilge olarak ekle</option>
        <option value="sena">🌸 Sena olarak ekle</option>
      </select>
      <textarea class="modal-input" id="note-text" placeholder="Notunu yaz…"></textarea>
      <div class="modal-actions">
        <button class="modal-btn" id="notes-cancel" type="button">Kapat</button>
        <button class="modal-btn primary" id="notes-add" type="button">Not ekle</button>
      </div>
    </div>
  </div>
</div>

<script>
const WORK = {{ lat: {WORK["lat"]}, lng: {WORK["lng"]} }};
const PINS = {json.dumps(pins, ensure_ascii=False)};
const IMAGES = {json.dumps(images_table, ensure_ascii=False)};
const API_BASE = '/dubai-homes/api';
const SHORTLIST_MODE = window.location.pathname.includes('/shortlist');

// ===== MAP =====
const map = L.map('map', {{ zoomControl: true, attributionControl: false }}).setView([25.12, 55.20], 11);
L.tileLayer('https://{{s}}.basemaps.cartocdn.com/rastertiles/voyager/{{z}}/{{x}}/{{y}}{{r}}.png', {{ maxZoom: 19 }}).addTo(map);

const bb1Icon = L.divIcon({{ html: '<div class="pin bb1"><span>BB1</span></div>', className: '', iconSize: [34,34], iconAnchor: [17,17] }});
L.marker([WORK.lat, WORK.lng], {{ icon: bb1Icon }}).addTo(map)
  .bindPopup('<div class="popup-title">Mazaya BB1</div><div class="popup-meta">JLT · iş yeri (referans)</div>');

// Marker — aynı bina koordinatındaki N ilan tek pin paylaşır, badge'de sayı
const bounds = [[WORK.lat, WORK.lng]];
const PIN_DATA = {{}};
const markersByListing = {{}};
const coordToListings = {{}};  // coordKey → [pin1, pin2, ...]
const coordKey = (lat, lng) => lat.toFixed(5) + ',' + lng.toFixed(5);
PINS.forEach(p => {{
  if (!p.lat || !p.lng) return;
  const k = coordKey(p.lat, p.lng);
  if (!coordToListings[k]) coordToListings[k] = [];
  coordToListings[k].push(p);
  PIN_DATA[p.listing_id] = p;
  bounds.push([p.lat, p.lng]);
}});

// Cluster yerine basit marker davranışı (kullanıcı tercihi — cluster karışık geldi)

function ensureMarker(lid) {{
  if (markersByListing[lid]) return markersByListing[lid];
  const p = PIN_DATA[lid];
  if (!p || !p.lat || !p.lng) return null;
  const k = coordKey(p.lat, p.lng);
  const group = coordToListings[k] || [p];
  // Leader: gruptaki ilk listing
  const leader = group[0];
  if (leader.listing_id !== lid && markersByListing[leader.listing_id]) {{
    markersByListing[lid] = markersByListing[leader.listing_id];
    return markersByListing[leader.listing_id];
  }}
  const n = group.length;
  const badgeText = n > 1 ? String(n) : String(leader.idx);
  const html = '<div class="pin ' + leader.cls + (n > 1 ? ' pin-multi' : '') + '" data-pin-listing="' + leader.listing_id + '"><span>' + badgeText + '</span></div>';
  const icon = L.divIcon({{ html, className: '', iconSize: [30,30], iconAnchor: [15,30] }});
  const marker = L.marker([leader.lat, leader.lng], {{ icon }}).addTo(map);
  marker._lid = leader.listing_id;
  marker._groupLids = group.map(g => g.listing_id);
  if (n === 1) {{
    const scoreStr = leader.score ? Number(leader.score).toFixed(0) + '/50' : '—';
    marker.bindPopup('<div class="popup-title">#' + leader.idx + ' ' + leader.name + '</div><div class="popup-meta">' + leader.community + '</div><div class="popup-price">' + leader.price + ' AED · ' + scoreStr + '</div>');
    marker.on('click', () => highlightCard(leader.listing_id));
  }} else {{
    // Multi-popup: aynı bina N ilan
    const itemsHtml = group.map(g => {{
      const sc = g.score ? Number(g.score).toFixed(0) : '—';
      return '<a href="#" data-popup-lid="' + g.listing_id + '" class="mp-item"><span class="mp-idx">#' + g.idx + '</span><span class="mp-name">' + g.name + '</span><span class="mp-price">' + g.price + ' AED</span><span class="mp-score">' + sc + '/50</span></a>';
    }}).join('');
    marker.bindPopup('<div class="multi-popup"><div class="mp-title">' + n + ' ilan · ' + leader.name + '</div><div class="mp-list">' + itemsHtml + '</div></div>', {{ maxWidth: 380, className: 'multi-listing-popup' }});
    marker.on('popupopen', () => {{
      document.querySelectorAll('.mp-item').forEach(a => {{
        a.addEventListener('click', e => {{
          e.preventDefault();
          const lid2 = a.dataset.popupLid;
          map.closePopup();
          // Lazy render — tıklanan ilan top 20'de yoksa renderLimit'i ona kadar yükselt
          if (lastVisibleSnapshot && lastVisibleSnapshot.length) {{
            const idx = lastVisibleSnapshot.findIndex(d => d.lid === lid2);
            if (idx >= renderLimit) {{
              renderLimit = idx + 1;
              applyFiltersAndSort(false);
            }}
          }}
          // Render bittikten sonra (frame sonrası) scroll + highlight
          requestAnimationFrame(() => {{
            const card = document.querySelector('.card[data-listing-id="' + lid2 + '"]');
            if (card) {{
              highlightCard(lid2);
              card.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
              // Pulse efekti — hangi karta gittiği görünsün
              card.style.transition = 'box-shadow .3s ease';
              card.style.boxShadow = '0 0 0 4px var(--denim), 0 12px 32px rgba(30,58,138,.3)';
              setTimeout(() => {{ card.style.boxShadow = ''; }}, 2200);
            }}
          }});
        }});
      }});
    }});
    marker.on('click', () => highlightCard(leader.listing_id));
  }}
  // Tüm group listing'leri aynı marker'ı paylaşır
  group.forEach(g => {{ markersByListing[g.listing_id] = marker; }});
  return marker;
}}
setTimeout(() => {{ try {{ map.fitBounds(bounds, {{ padding: [40,40] }}); }} catch (e) {{}} }}, 250);

function highlightCard(lid) {{
  document.querySelectorAll('.card').forEach(c => c.classList.remove('highlighted'));
  const c = document.querySelector('.card[data-listing-id="' + lid + '"]');
  if (c) {{
    c.classList.add('highlighted');
    c.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }}
}}

// ===== INFO PANEL =====
document.getElementById('info-toggle').addEventListener('click', () => {{
  const p = document.getElementById('info-panel');
  const b = document.getElementById('info-toggle');
  p.classList.toggle('open');
  b.classList.toggle('active', p.classList.contains('open'));
}});

// ===== MENU =====
const menuBtn = document.getElementById('menu-btn');
const menuDrop = document.getElementById('menu-dropdown');
menuBtn.addEventListener('click', e => {{ e.stopPropagation(); menuDrop.classList.toggle('open'); }});
document.addEventListener('click', e => {{ if (!menuDrop.contains(e.target) && e.target !== menuBtn) menuDrop.classList.remove('open'); }});
document.querySelectorAll('.menu-item[data-page]').forEach(item => {{
  item.addEventListener('click', () => {{
    const page = item.dataset.page;
    if (page === 'shortlist') return; // link gibi
    document.querySelectorAll('.menu-item').forEach(i => i.classList.remove('active'));
    item.classList.add('active');
    menuDrop.classList.remove('open');
    document.body.classList.remove('show-elenenler', 'show-kararsiz', 'show-humfav');
    if (page === 'elenenler') document.body.classList.add('show-elenenler');
    else if (page === 'kararsiz') document.body.classList.add('show-kararsiz');
    else if (page === 'humfav') document.body.classList.add('show-humfav');
    syncMapPins();
    updateListHeader(page);
  }});
}});
function updateListHeader(page) {{
  const titleMap = {{
    main: 'İlanlar <em>· Marina, JBR, Bluewaters</em>',
    elenenler: 'Elenenler',
    kararsiz: 'Kararsız ilanlar',
    humfav: 'Hüm\\'ün çok beğendikleri',
  }};
  document.getElementById('list-header-title').innerHTML = titleMap[page] || titleMap.main;
}}

// ===== GALLERY (per-card carousel) =====
document.querySelectorAll('.card .gallery').forEach(g => {{
  const track = g.querySelector('.gallery-track');
  const dots = g.querySelectorAll('.gallery-dot');
  const counter = g.querySelector('.gallery-counter');
  const total = parseInt(g.dataset.photos || '1', 10);
  let i = 0;
  function go(n) {{
    if (total < 2) return;
    i = (n + total) % total;
    track.style.transform = 'translateX(-' + (i*100) + '%)';
    dots.forEach((d, k) => d.classList.toggle('active', k === i));
    if (counter) counter.textContent = (i+1) + '/' + total;
  }}
  const prev = g.querySelector('.gallery-arrow.prev');
  const next = g.querySelector('.gallery-arrow.next');
  if (prev) prev.addEventListener('click', e => {{ e.stopPropagation(); go(i-1); }});
  if (next) next.addEventListener('click', e => {{ e.stopPropagation(); go(i+1); }});
  dots.forEach(d => d.addEventListener('click', e => {{ e.stopPropagation(); go(parseInt(d.dataset.i, 10)); }}));
}});

// ===== CARD ↔ PIN SYNC =====
document.querySelectorAll('.card').forEach(card => {{
  const lid = card.dataset.listingId;
  card.addEventListener('mouseenter', () => {{
    const m = markersByListing[lid];
    if (!m) return;
    const el = m.getElement();
    if (el) {{ const pin = el.querySelector('.pin'); if (pin) pin.classList.add('active'); }}
  }});
  card.addEventListener('mouseleave', () => {{
    const m = markersByListing[lid];
    if (!m) return;
    const el = m.getElement();
    if (el) {{ const pin = el.querySelector('.pin'); if (pin) pin.classList.remove('active'); }}
  }});
}});

// Checkbox → harita
document.querySelectorAll('.map-cb').forEach(cb => {{
  cb.addEventListener('change', e => {{
    e.stopPropagation();
    const lid = cb.dataset.listingId;
    const m = markersByListing[lid];
    if (!m) return;
    const el = m.getElement();
    if (!el) return;
    const pin = el.querySelector('.pin');
    if (!pin) return;
    if (cb.checked) {{
      pin.classList.add('pin-selected');
      m.openPopup();
      map.flyTo(m.getLatLng(), Math.max(map.getZoom(), 14), {{ duration: 0.5 }});
    }} else {{
      pin.classList.remove('pin-selected');
    }}
  }});
}});

// Card hover → pin büyüsün + (kuvvetli vurgu). Card click → focus mode aç (diğer pin'ler söner) + flyTo + popup.
function pinEl(lid) {{
  const m = markersByListing[lid];
  if (!m) return null;
  const ic = m._icon;
  return ic ? ic.querySelector('.pin') || ic : null;
}}
function clearPinSelection() {{
  document.querySelectorAll('.pin.pin-selected').forEach(p => p.classList.remove('pin-selected'));
  document.body.classList.remove('map-focus');
}}
document.querySelectorAll('.card').forEach(card => {{
  const lid = card.dataset.listingId;
  // hover — sadece pin büyür, focus mode tetiklenmez
  card.addEventListener('mouseenter', () => {{
    const pin = pinEl(lid);
    if (pin) pin.classList.add('pin-hover');
  }});
  card.addEventListener('mouseleave', () => {{
    const pin = pinEl(lid);
    if (pin) pin.classList.remove('pin-hover');
  }});
  // click — pin seçili, focus mode, flyTo + popup
  card.addEventListener('click', e => {{
    if (e.target.closest('.act') || e.target.closest('.gallery-arrow') || e.target.closest('.gallery-dot') ||
        e.target.closest('.gallery-fullscreen-btn') || e.target.closest('.info-link') ||
        e.target.closest('.map-cb') || e.target.closest('.duplicate-banner')) return;
    const m = markersByListing[lid];
    if (!m) return;
    clearPinSelection();
    const pin = pinEl(lid);
    if (pin) pin.classList.add('pin-selected');
    document.body.classList.add('map-focus');
    map.flyTo(m.getLatLng(), Math.max(map.getZoom(), 15), {{ duration: 0.6 }});
    m.openPopup();
  }});
}});
// Popup kapanınca focus mode kalk
map.on('popupclose', clearPinSelection);
// Harita boş alana tıklayınca da temizle
map.on('click', clearPinSelection);

// ===== FILTER + SORT =====
const allCards = Array.from(document.querySelectorAll('#cards-container .card'));
const cardData = allCards.map(c => ({{
  el: c,
  lid: c.dataset.listingId,
  score: parseFloat(c.dataset.score) || 0,
  driveMin: parseFloat(c.dataset.driveMin) || 999,
  marinaMin: parseFloat(c.dataset.marinaMin) || 9999,
  price: parseFloat(c.dataset.price) || 0,
  size: parseFloat(c.dataset.size) || 0,
  bedrooms: parseInt(c.dataset.bedrooms) || 0,
  segment: c.dataset.segment || '',
  buildingName: (c.dataset.buildingName || '').toLowerCase(),
  community: (c.dataset.community || '').toLowerCase(),
  furnishing: c.dataset.furnishing || 'unknown',
  pets: c.dataset.pets || 'no',
  gym: c.dataset.gym || 'no',
  chiller: c.dataset.chiller || 'no',
  source: c.dataset.source || 'propertyfinder',
  developer: c.dataset.developer || 'unknown',
  premiumDev: c.dataset.premiumDev === '1',
  manuelResearch: c.dataset.manuelResearch === '1',
  period: c.dataset.period || 'yearly',
  qualityRejected: c.dataset.qualityRejected === '1',
}}));

// Lazy render — 20 başlangıç, scroll'da +20 (DOM + Leaflet marker creation maliyetini düşürür)
const PAGE_SIZE = 20;
let renderLimit = PAGE_SIZE;
let lastVisibleSnapshot = [];

function applyFiltersAndSort(resetLimit = true) {{
  const v = id => document.getElementById(id).value;
  const areaVal = v('f-area');
  const priceMin = parseInt(v('f-price-min')) || 0;
  const priceMax = parseInt(v('f-price-max')) || 999999;
  const periodVal = v('f-period');
  const petsVal = v('f-pets');
  const gymVal = v('f-gym');
  const chillerVal = v('f-chiller');
  const sourceVal = v('f-source');
  const devVal = v('f-developer');
  const furnVal = v('f-furn');
  const brVal = v('f-br');
  const segVal = v('f-segment');
  const manuelVal = v('f-manuel');
  const sortVal = v('f-sort');

  // Aksiyon mode filter — toolbar toggle'ları (Elenenler/Kararsız/Hüm-Bilge-Yenge favorileri)
  const bodyCls = document.body.classList;
  let actionMode = null;
  if      (bodyCls.contains('show-shortlist')) actionMode = ['_shortlist'];
  else if (bodyCls.contains('show-elenenler')) actionMode = ['_eledi'];
  else if (bodyCls.contains('show-kararsiz'))  actionMode = ['humeyra-kararsiz', 'oguz-kararsiz', 'kararsiz'];  // sadece Hüm/Oğuz
  else if (bodyCls.contains('show-humfav'))    actionMode = ['humeyra-begendi', 'hum-favori'];
  else if (bodyCls.contains('show-bilge'))     actionMode = ['bilge-begendi'];
  else if (bodyCls.contains('show-yenge'))     actionMode = ['sena-begendi', 'yenge-begendi'];
  else if (bodyCls.contains('show-bskararsiz')) actionMode = ['bilge-kararsiz', 'sena-kararsiz'];

  let visible = cardData.filter(d => {{
    if (actionMode) {{
      const st = actionsState[d.lid];
      const acts = stateActions(st);
      // actionMode'da listelenmiş action'lardan en az biri varsa eşleşir
      const matched = actionMode.some(am => {{
        if (acts.includes(am)) return true;
        // Suffix-based match: 'eledi' → herhangi bir persona-eledi yakalansın
        if (am === '_eledi')   return acts.some(a => a.endsWith('-eledi'));
        if (am === '_kararsiz')return acts.some(a => a.endsWith('-kararsiz') || a === 'kararsiz');
        if (am === '_shortlist')return acts.some(a => a.endsWith('-shortlist') || a === 'shortlist');
        return false;
      }});
      if (!matched) return false;
      return true;
    }}
    if (areaVal !== 'all' && d.community !== areaVal) return false;
    if (periodVal !== 'all' && d.period !== periodVal) return false;
    if (petsVal !== 'all' && d.pets !== petsVal) return false;
    if (gymVal !== 'all' && d.gym !== gymVal) return false;
    if (chillerVal !== 'all' && d.chiller !== chillerVal) return false;
    if (sourceVal !== 'all' && d.source !== sourceVal) return false;
    if (devVal !== 'all') {{
      if (devVal === 'premium' && !d.premiumDev) return false;
      else if (devVal === 'other' && (d.premiumDev || !d.developer || d.developer === 'unknown')) return false;
      else if (devVal === 'unknown' && d.developer && d.developer !== 'unknown') return false;
      else if (devVal !== 'premium' && devVal !== 'other' && devVal !== 'unknown' && d.developer !== devVal) return false;
    }}
    if (furnVal !== 'all' && d.furnishing !== furnVal) return false;
    if (brVal !== 'all' && String(d.bedrooms) !== brVal) return false;
    if (segVal !== 'all' && d.segment !== segVal) return false;
    if (manuelVal === 'yes' && !d.manuelResearch) return false;
    if (manuelVal === 'no' && d.manuelResearch) return false;
    // Price slider — min/max range
    if (d.price < priceMin || d.price > priceMax) return false;
    return true;
  }});

  const cmp = {{
    'score-desc': (a,b) => b.score - a.score,
    'score-asc':  (a,b) => a.score - b.score,
    'price-asc':  (a,b) => a.price - b.price,
    'price-desc': (a,b) => b.price - a.price,
    'size-desc':  (a,b) => b.size - a.size,
    'size-asc':   (a,b) => a.size - b.size,
    'bb1':        (a,b) => a.driveMin - b.driveMin,
    'marina':     (a,b) => a.marinaMin - b.marinaMin,
    'name':       (a,b) => a.buildingName.localeCompare(b.buildingName, 'tr'),
  }}[sortVal] || ((a,b) => 0);
  visible.sort((a,b) => (a.qualityRejected - b.qualityRejected) || cmp(a,b));

  if (resetLimit) renderLimit = PAGE_SIZE;
  lastVisibleSnapshot = visible;

  const list = document.getElementById('cards-container');
  allCards.forEach(c => c.style.display = 'none');
  list.innerHTML = '';
  const renderNow = visible.slice(0, renderLimit);
  renderNow.forEach(d => {{ d.el.style.display = ''; list.appendChild(d.el); }});

  // Sentinel — SADECE manuel button. IntersectionObserver kaldırıldı (otomatik load 4333'ü açıyordu).
  if (visible.length > renderLimit) {{
    const sentinel = document.createElement('div');
    sentinel.id = 'scroll-sentinel';
    sentinel.style.cssText = 'padding:28px 16px;text-align:center;';
    const remaining = visible.length - renderLimit;
    const nextBatch = Math.min(PAGE_SIZE, remaining);
    sentinel.innerHTML =
      '<button id="load-more-btn" style="padding:14px 28px;border:1px solid var(--denim);background:var(--white);border-radius:10px;cursor:pointer;font-weight:700;color:var(--denim);font-size:14px;letter-spacing:0.02em;">↓ Sonraki ' + nextBatch + ' ilanı yükle</button>' +
      '<div style="margin-top:10px;color:var(--ink-3);font-size:12px;">Şu an gösterilen: <strong style="color:var(--ink)">' + renderLimit + '</strong> · Toplam: <strong style="color:var(--ink)">' + visible.length + '</strong> · Kalan: ' + remaining + '</div>' +
      (remaining > PAGE_SIZE ? '<button id="load-all-btn" style="margin-top:8px;padding:8px 16px;border:1px solid var(--line);background:transparent;border-radius:8px;cursor:pointer;font-size:12px;color:var(--ink-3);">Tümünü yükle (yavaş olabilir)</button>' : '');
    list.appendChild(sentinel);
    document.getElementById('load-more-btn').addEventListener('click', (ev) => {{
      // 2026-06-12 Oğuz: butona basınca scroll değişmesin — kullanıcı kendisi inecek
      const pane = document.getElementById('list-pane') || document.scrollingElement;
      const savedScrollTop = pane ? pane.scrollTop : 0;
      renderLimit += PAGE_SIZE;
      applyFiltersAndSort(false);
      requestAnimationFrame(() => {{
        if (pane) pane.scrollTop = savedScrollTop;
      }});
    }});
    const allBtn = document.getElementById('load-all-btn');
    if (allBtn) allBtn.addEventListener('click', () => {{
      if (!confirm('Tüm ' + lastVisibleSnapshot.length + ' ilanı yüklemek isteyenler harita ve sayfa yavaşlamasını kabul ediyor demek. Devam?')) return;
      renderLimit = lastVisibleSnapshot.length;
      applyFiltersAndSort(false);
    }});
  }}

  document.getElementById('visible-count').textContent = visible.length;
  document.getElementById('empty-page').style.display = visible.length === 0 ? 'block' : 'none';

  collapseDuplicateGroups();
  syncMapPins();
}}

function collapseDuplicateGroups() {{
  const visibleCards = Array.from(document.querySelectorAll('#cards-container .card')).filter(c => c.style.display !== 'none');
  visibleCards.forEach(c => c.classList.remove('dup-hidden'));
  const groups = {{}};
  visibleCards.forEach(c => {{
    const gid = c.dataset.dupGroup;
    const strength = c.dataset.dupStrength;
    if (gid && (strength === 'STRONG' || strength === 'MEDIUM')) {{
      (groups[gid] = groups[gid] || []).push(c);
    }}
  }});
  Object.entries(groups).forEach(([gid, cards]) => {{
    if (cards.length < 2) return;
    const expanded = window._dupExpanded && window._dupExpanded[gid];
    cards.slice(1).forEach(c => {{ if (!expanded) c.classList.add('dup-hidden'); }});
    cards.forEach(c => {{
      const banner = c.querySelector('.duplicate-banner');
      if (banner) {{
        const toggle = banner.querySelector('.dup-toggle');
        if (toggle) toggle.textContent = expanded ? '↑ gizle' : `↓ +${{cards.length - 1}}`;
      }}
    }});
  }});
}}
window._dupExpanded = {{}};
document.addEventListener('click', e => {{
  const banner = e.target.closest('.duplicate-banner');
  if (!banner) return;
  if (banner.dataset.dupStrength === 'WEAK') return;
  const gid = banner.dataset.dupGroup;
  if (!gid) return;
  window._dupExpanded[gid] = !window._dupExpanded[gid];
  collapseDuplicateGroups();
  syncMapPins();
}});

function syncMapPins() {{
  // DOM'daki 20 karta DEĞİL — filtreden geçen TÜM ilanların pinleri (lastVisibleSnapshot).
  // Liste lazy ama harita FULL: filtre 4255 ilanı geçiyorsa 4255 pin haritada.
  const visibleIds = new Set();
  lastVisibleSnapshot.forEach(d => visibleIds.add(d.lid));
  // Aynı koordda multiple listing varsa leader sadece — group marker'lar paylaşılıyor
  visibleIds.forEach(lid => ensureMarker(lid));
  const visBounds = [[WORK.lat, WORK.lng]];
  const seenMarkers = new Set();
  for (const lid in markersByListing) {{
    const m = markersByListing[lid];
    if (seenMarkers.has(m)) continue;  // Aynı marker farklı lid'lerle paylaşılıyor olabilir
    seenMarkers.add(m);
    // Marker'ın group lid'lerinden EN AZ BİRİ visible mı?
    const groupVisible = (m._groupLids || [lid]).some(gl => visibleIds.has(gl));
    if (groupVisible) {{
      if (!map.hasLayer(m)) m.addTo(map);
      const ll = m.getLatLng();
      visBounds.push([ll.lat, ll.lng]);
    }} else {{
      if (map.hasLayer(m)) map.removeLayer(m);
    }}
  }}
  if (visBounds.length > 1) {{
    try {{ map.fitBounds(visBounds, {{ padding: [40,40], maxZoom: 15 }}); }} catch (e) {{}}
  }}
}}

// Price slider — çift uçlu range, track + label güncelle
function updatePriceSlider() {{
  const minEl = document.getElementById('f-price-min');
  const maxEl = document.getElementById('f-price-max');
  const trackEl = document.getElementById('price-track');
  const labelMin = document.getElementById('price-min-val');
  const labelMax = document.getElementById('price-max-val');
  let lo = parseInt(minEl.value);
  let hi = parseInt(maxEl.value);
  if (lo > hi) {{ [lo, hi] = [hi, lo]; minEl.value = lo; maxEl.value = hi; }}
  const range = parseInt(minEl.max) - parseInt(minEl.min);
  const leftPct = ((lo - parseInt(minEl.min)) / range) * 100;
  const widthPct = ((hi - lo) / range) * 100;
  trackEl.style.left = leftPct + '%';
  trackEl.style.width = widthPct + '%';
  labelMin.textContent = (lo >= 1000 ? Math.round(lo/1000) + 'k' : lo) + ' AED';
  labelMax.textContent = (hi >= 1000 ? Math.round(hi/1000) + 'k' : hi) + ' AED';
}}
['f-price-min', 'f-price-max'].forEach(id => {{
  const el = document.getElementById(id);
  if (el) {{
    el.addEventListener('input', () => {{ updatePriceSlider(); applyFiltersAndSort(); }});
  }}
}});
updatePriceSlider();

['f-area','f-period','f-pets','f-gym','f-chiller','f-source','f-developer','f-furn','f-br','f-segment','f-manuel','f-sort'].forEach(id => {{
  document.getElementById(id).addEventListener('change', () => applyFiltersAndSort(true));
}});

// Toolbar toggle — 6 mod: elenenler / kararsiz / humfav / bilge / yenge / shortlist.
// Tek aktif (radio behavior). Body class + applyFiltersAndSort tetiklenir → cardData yeniden filtrelenir.
const TOGGLE_IDS = ['toggle-elenenler', 'toggle-kararsiz', 'toggle-humfav', 'toggle-bilge', 'toggle-yenge', 'toggle-bskararsiz', 'toggle-shortlist'];
const ALL_MODE_CLASSES = ['show-elenenler', 'show-kararsiz', 'show-humfav', 'show-bilge', 'show-yenge', 'show-bskararsiz', 'show-shortlist'];
const MODE_LABELS = {{
  elenenler: '👎 Elenenler — Hümeyra veya Oğuz\\'un elediği ilanlar',
  kararsiz:  '❓ Kararsız — Hümeyra/Oğuz karar veremediği ilanlar',
  humfav:    '💖 Hüm favorileri — Hümeyra\\'nın çok beğendikleri',
  bilge:     '💎 Bilge favorileri — Bilge\\'nin beğendikleri',
  yenge:     '🌸 Sena favorileri — Sena\\'nın beğendikleri',
  bskararsiz: '💎🌸 Bilge & Sena kararsız — Bilge veya Sena karar veremediği ilanlar',
  shortlist: '⭐ Shortlist — kısa listene aldıkların',
}};
// ÇİFTE KAYNAK: hem body class hem button.active — biri fail olursa diğeri tetikler
function clearAllModes() {{
  document.body.classList.remove(...ALL_MODE_CLASSES);
  TOGGLE_IDS.forEach(tid => {{
    const b = document.getElementById(tid);
    if (b) b.classList.remove('active');
  }});
}}
TOGGLE_IDS.forEach(id => {{
  const btn = document.getElementById(id);
  if (!btn) {{ console.warn('Toggle button bulunamadı:', id); return; }}
  btn.addEventListener('click', () => {{
    const mode = id.replace('toggle-', '');
    const cls = 'show-' + mode;
    const wasOn = document.body.classList.contains(cls);
    clearAllModes();
    if (!wasOn) {{
      document.body.classList.add(cls);
      btn.classList.add('active');
      const lblEl = document.getElementById('active-mode-label');
      if (lblEl) lblEl.textContent = MODE_LABELS[mode] || mode;
    }}
    applyFiltersAndSort(true);
  }});
}});
// "Tüm listeye dön" — herhangi bir mod aktifken görünür, tek tıkla kapatır
document.getElementById('clear-mode-btn')?.addEventListener('click', () => {{
  clearAllModes();
  applyFiltersAndSort(true);
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}});

// ===== ACTIONS =====
const ACTION_LABELS = {{
  // Yeni multi-action format (persona-state)
  'humeyra-eledi':     'Hümeyra Eledi',     'humeyra-kararsiz': 'Hümeyra Kararsız',
  'humeyra-begendi':   'Hümeyra Beğendi',   'humeyra-shortlist':'Hümeyra Shortlist',
  'oguz-eledi':        'Oğuz Eledi',        'oguz-kararsiz':    'Oğuz Kararsız',
  'oguz-begendi':      'Oğuz Beğendi',      'oguz-shortlist':   'Oğuz Shortlist',
  'bilge-eledi':       'Bilge Eledi',       'bilge-kararsiz':   'Bilge Kararsız',
  'bilge-begendi':     'Bilge Beğendi',     'bilge-shortlist':  'Bilge Shortlist',
  'sena-eledi':        'Sena Eledi',        'sena-kararsiz':    'Sena Kararsız',
  'sena-begendi':      'Sena Beğendi',      'sena-shortlist':   'Sena Shortlist',
  // Legacy alias'lar
  'shortlist': 'Shortlist', 'kararsiz': 'Kararsız', 'hum-favori': 'Hüm ÇOK Beğendi', 'yenge-begendi': 'Sena Beğendi',
}};
// Yardımcı: state'in tüm actions'ını array olarak döner (yeni format) — eski format'la geri uyumlu
function stateActions(st) {{
  if (!st) return [];
  if (Array.isArray(st.actions)) return st.actions;
  if (st.action) return [st.action];
  return [];
}}
const ACTION_CLASSES = ['act-humeyra-eledi', 'act-oguz-eledi', 'act-shortlist', 'act-kararsiz', 'act-hum-favori', 'act-bilge-begendi', 'act-yenge-begendi'];
let actionsState = {{}};

async function fetchActions() {{
  try {{
    const r = await fetch(API_BASE + '/actions');
    if (!r.ok) throw new Error('http ' + r.status);
    const data = await r.json();
    actionsState = data.actions || {{}};
    applyActionsToCards();
    updateCounters();
    syncMapPins();
  }} catch (e) {{ console.error('fetchActions failed', e); }}
}}
async function postAction(listing_id, action, reason, mode) {{
  const r = await fetch(API_BASE + '/action', {{
    method: 'POST', headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{ listing_id, action, reason: reason || '', mode: mode || 'toggle' }})
  }});
  if (!r.ok) throw new Error('http ' + r.status);
  return r.json();
}}
function actBtnClass(action) {{
  return {{ 'humeyra-eledi': 'act-hum-eledi', 'oguz-eledi': 'act-oguz-eledi',
           'shortlist': 'act-shortlist', 'kararsiz': 'act-kararsiz', 'hum-favori': 'act-humfav' }}[action];
}}
function applyActionsToCards() {{
  document.querySelectorAll('.card').forEach(card => {{
    const lid = card.dataset.listingId;
    const state = actionsState[lid];
    // reset
    card.querySelectorAll('.act').forEach(b => b.classList.remove('active'));
    ACTION_CLASSES.forEach(c => card.classList.remove(c));
    card.querySelector('.card-user-banner')?.remove();

    // Notes
    const notesBtn = card.querySelector('.act-notes');
    const notesCount = (state?.notes?.length) || 0;
    if (notesBtn) {{
      notesBtn.classList.toggle('has-notes', notesCount > 0);
      const span = notesBtn.querySelector('.notes-count');
      if (span) span.textContent = notesCount;
    }}

    // SHORTLIST_MODE filtreleme applyFiltersAndSort içinde yapılıyor — burada CSS class ile gizleme yok

    const allActions = stateActions(state);
    if (!allActions.length) return;
    // Her aksiyon için ilgili butonu active yap + kart class'ı ekle
    const btnClsMap = {{
      'humeyra-eledi': 'act-hum-eledi', 'humeyra-kararsiz': 'act-kararsiz',
      'humeyra-begendi': 'act-humfav', 'humeyra-shortlist': 'act-shortlist',
      'oguz-eledi': 'act-oguz-eledi', 'oguz-kararsiz': 'act-kararsiz', 'oguz-shortlist': 'act-shortlist',
      'bilge-begendi': 'act-bilge', 'bilge-kararsiz': 'act-bilge-kararsiz',
      'sena-begendi': 'act-yenge', 'sena-kararsiz': 'act-sena-kararsiz',
      // legacy
      'hum-favori': 'act-humfav', 'yenge-begendi': 'act-yenge',
      'kararsiz': 'act-kararsiz', 'shortlist': 'act-shortlist',
    }};
    allActions.forEach(a => {{
      const cls = btnClsMap[a];
      if (cls) {{
        const btn = card.querySelector('.' + cls);
        if (btn) btn.classList.add('active');
      }}
      card.classList.add('act-' + a);
    }});

    // Banner — birincil aksiyona göre (öncelik: shortlist > favori > kararsız > eleme)
    const priority = ['humeyra-shortlist','oguz-shortlist','bilge-shortlist','sena-shortlist','shortlist',
                      'humeyra-begendi','bilge-begendi','sena-begendi','oguz-begendi','hum-favori','yenge-begendi',
                      'humeyra-kararsiz','oguz-kararsiz','bilge-kararsiz','sena-kararsiz','kararsiz',
                      'humeyra-eledi','oguz-eledi','bilge-eledi','sena-eledi'];
    const primary = priority.find(p => allActions.includes(p)) || allActions[0];
    const bannerClsMap = {{
      'humeyra-shortlist': 'uab-shortlist', 'oguz-shortlist': 'uab-shortlist', 'bilge-shortlist': 'uab-shortlist', 'sena-shortlist': 'uab-shortlist', 'shortlist': 'uab-shortlist',
      'humeyra-begendi': 'uab-hum-fav', 'oguz-begendi': 'uab-hum-fav', 'hum-favori': 'uab-hum-fav',
      'bilge-begendi': 'uab-bilge',  'sena-begendi': 'uab-yenge', 'yenge-begendi': 'uab-yenge',
      'humeyra-kararsiz': 'uab-kararsiz', 'oguz-kararsiz': 'uab-kararsiz', 'bilge-kararsiz': 'uab-kararsiz', 'sena-kararsiz': 'uab-kararsiz', 'kararsiz': 'uab-kararsiz',
      'humeyra-eledi': 'uab-eleme', 'oguz-eledi': 'uab-eleme', 'bilge-eledi': 'uab-eleme', 'sena-eledi': 'uab-eleme',
    }};
    const bannerCls = bannerClsMap[primary] || 'uab-shortlist';
    const banner = document.createElement('div');
    banner.className = 'card-user-banner ' + bannerCls;
    const lbl = ACTION_LABELS[primary] || primary;
    banner.textContent = allActions.length > 1 ? (lbl + ' +' + (allActions.length-1)) : lbl;
    card.appendChild(banner);
  }});
}}

function updateCounters() {{
  let el = 0, sh = 0, kar = 0, hum = 0, bil = 0, sen = 0, bsk = 0;
  for (const lid in actionsState) {{
    const acts = stateActions(actionsState[lid]);
    if (acts.some(a => a.endsWith('-eledi'))) el++;
    if (acts.some(a => a.endsWith('-shortlist') || a === 'shortlist')) sh++;
    // Hüm/Oğuz kararsız (eski toggle scope'u)
    if (acts.includes('humeyra-kararsiz') || acts.includes('oguz-kararsiz') || acts.includes('kararsiz')) kar++;
    if (acts.includes('humeyra-begendi') || acts.includes('hum-favori')) hum++;
    if (acts.includes('bilge-begendi')) bil++;
    if (acts.includes('sena-begendi') || acts.includes('yenge-begendi')) sen++;
    if (acts.includes('bilge-kararsiz') || acts.includes('sena-kararsiz')) bsk++;
  }}
  const set = (id, n) => {{ const e = document.getElementById(id); if (e) e.textContent = n; }};
  set('cnt-elenenler', el); set('cnt-shortlist', sh); set('cnt-kararsiz', kar);
  set('cnt-humfav', hum); set('cnt-bilge', bil); set('cnt-yenge', sen);
  set('cnt-bskararsiz', bsk);
  set('menu-count-elenenler', el); set('menu-count-shortlist', sh); set('menu-count-kararsiz', kar);
  set('menu-count-humfav', hum); set('menu-count-bilge', bil); set('menu-count-yenge', sen);
}}

// Modal
let modalPending = null;
function openModal(lid, action) {{
  modalPending = {{ lid, action }};
  const titleMap = {{
    'humeyra-eledi': 'Hümeyra — neden eledin?',
    'oguz-eledi':    'Oğuz — neden eledin?',
    'bilge-eledi':   'Bilge — neden eledi?',
    'sena-eledi':    'Sena — neden eledi?',
  }};
  document.getElementById('modal-title').textContent = titleMap[action] || 'Neden eledin?';
  document.getElementById('modal-reason').value = '';
  document.getElementById('action-modal').classList.add('visible');
  setTimeout(() => document.getElementById('modal-reason').focus(), 100);
}}
function closeModal() {{ modalPending = null; document.getElementById('action-modal').classList.remove('visible'); }}
document.getElementById('modal-cancel').addEventListener('click', closeModal);
document.getElementById('action-modal').addEventListener('click', e => {{ if (e.target.id === 'action-modal') closeModal(); }});
document.getElementById('modal-confirm').addEventListener('click', async () => {{
  if (!modalPending) return;
  const reason = document.getElementById('modal-reason').value.trim();
  const {{ lid, action }} = modalPending;
  closeModal();
  try {{
    const resp = await postAction(lid, action, reason, 'toggle');
    const existing = actionsState[lid] || {{}};
    actionsState[lid] = {{
      actions: resp.actions || [],
      reason: reason,
      notes: existing.notes || [],
      timestamp: new Date().toISOString(),
    }};
    applyActionsToCards(); updateCounters(); syncMapPins();
  }} catch (e) {{ alert('Kaydedilemedi: ' + e.message); }}
}});

// Action button delegation
document.getElementById('cards-container').addEventListener('click', async e => {{
  const btn = e.target.closest('.act');
  if (!btn) return;
  e.stopPropagation();
  const card = btn.closest('.card');
  const lid = card.dataset.listingId;
  const act = btn.dataset.act;

  if (act === 'notes') {{ openNotesModal(lid); return; }}
  if (act === 'photos') {{
    const buildingName = (card.querySelector('.title-text')?.textContent) || 'İlan';
    const images = IMAGES[lid] || [];
    openGalleryModal(buildingName, images);
    return;
  }}
  if (act === 'detail') {{
    const detail = card.querySelector('.card-detail');
    if (detail) {{
      const open = detail.classList.toggle('open');
      btn.classList.toggle('open', open);
      if (open) detail.scrollIntoView({{ behavior: 'smooth', block: 'nearest' }});
    }}
    return;
  }}

  // Multi-action toggle: aynı butona tekrar tıklanırsa o aksiyon kaldırılır,
  // farklı bir butona tıklanırsa o aksiyon kümeye EKLENİR (replace değil).
  const curActs = stateActions(actionsState[lid]);
  const isOn = curActs.includes(act);
  // Eleme aksiyonları AÇILIRKEN reason modal'ı sor (kapatırken sorma — direkt toggle remove)
  if (!isOn && (act === 'humeyra-eledi' || act === 'oguz-eledi' || act === 'bilge-eledi' || act === 'sena-eledi')) {{
    openModal(lid, act); return;
  }}
  btn.disabled = true;
  try {{
    const resp = await postAction(lid, act, '', 'toggle');
    const newActs = resp.actions || [];
    const existing = actionsState[lid] || {{}};
    if (!newActs.length && !(existing.notes && existing.notes.length)) {{
      delete actionsState[lid];
    }} else {{
      actionsState[lid] = {{
        actions: newActs,
        reason: existing.reason || '',
        notes: existing.notes || [],
        timestamp: new Date().toISOString(),
      }};
    }}
    applyActionsToCards(); updateCounters(); syncMapPins();
  }} catch (e) {{ alert('Kaydedilemedi: ' + e.message); }}
  btn.disabled = false;
}});

// Fullscreen photo button (gallery icon inside slide area)
document.querySelectorAll('.gallery-fullscreen-btn').forEach(btn => {{
  btn.addEventListener('click', e => {{
    e.stopPropagation();
    const card = btn.closest('.card');
    const lid = card?.dataset?.listingId;
    const images = (lid && IMAGES[lid]) || [];
    const buildingName = (card?.querySelector('.title-text')?.textContent) || 'İlan';
    openGalleryModal(buildingName, images);
  }});
}});

// ===== NOTES MODAL =====
let notesModalLid = null;
function openNotesModal(lid) {{
  notesModalLid = lid;
  const card = document.querySelector('.card[data-listing-id="' + lid + '"]');
  const buildingName = card?.querySelector('.title-text')?.textContent || lid;
  document.getElementById('notes-modal-building').textContent = buildingName;
  renderNotesList();
  document.getElementById('note-text').value = '';
  document.getElementById('notes-modal').classList.add('visible');
  setTimeout(() => document.getElementById('note-text').focus(), 100);
}}
function closeNotesModal() {{ notesModalLid = null; document.getElementById('notes-modal').classList.remove('visible'); }}
function renderNotesList() {{
  const listEl = document.getElementById('notes-list');
  const notes = (actionsState[notesModalLid]?.notes) || [];
  if (!notes.length) {{ listEl.innerHTML = '<div style="text-align:center; color:var(--ink-3); font-size:12px; padding:20px;">Henüz not yok.</div>'; return; }}
  listEl.innerHTML = notes.map((n, i) => {{
    const date = n.timestamp ? new Date(n.timestamp).toLocaleString('tr-TR', {{dateStyle:'short', timeStyle:'short'}}) : '';
    const author = {{ humeyra: '💗 Hümeyra', oguz: '💙 Oğuz', bilge: '💎 Bilge', sena: '🌸 Sena' }}[n.author] || n.author;
    const safe = (n.text || '').replace(/[<>&]/g, c => ({{'<':'&lt;','>':'&gt;','&':'&amp;'}}[c]));
    return '<div class="note-item note-' + n.author + '"><div class="note-author"><span>' + author + '</span><span><span class="note-meta">' + date + '</span> <button class="note-delete" data-note-idx="' + i + '">×</button></span></div><div class="note-text">' + safe + '</div></div>';
  }}).join('');
  listEl.querySelectorAll('.note-delete').forEach(btn => {{
    btn.addEventListener('click', async e => {{
      e.stopPropagation();
      const idx = parseInt(btn.dataset.noteIdx);
      btn.disabled = true;
      try {{
        const r = await fetch(API_BASE + '/note/delete', {{
          method: 'POST', headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ listing_id: notesModalLid, index: idx }})
        }});
        if (!r.ok) throw new Error('http ' + r.status);
        if (actionsState[notesModalLid]?.notes) {{
          actionsState[notesModalLid].notes.splice(idx, 1);
          if (!actionsState[notesModalLid].notes.length && !actionsState[notesModalLid].action) delete actionsState[notesModalLid];
        }}
        renderNotesList(); applyActionsToCards();
      }} catch (err) {{ alert('Silinemedi: ' + err.message); btn.disabled = false; }}
    }});
  }});
}}
document.getElementById('notes-cancel').addEventListener('click', closeNotesModal);
document.getElementById('notes-modal').addEventListener('click', e => {{ if (e.target.id === 'notes-modal') closeNotesModal(); }});
document.getElementById('notes-add').addEventListener('click', async () => {{
  const text = document.getElementById('note-text').value.trim();
  const author = document.getElementById('note-author').value;
  if (!text) {{ alert('Not boş olamaz'); return; }}
  try {{
    const r = await fetch(API_BASE + '/note', {{
      method: 'POST', headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ listing_id: notesModalLid, author, text }})
    }});
    if (!r.ok) throw new Error('http ' + r.status);
    if (!actionsState[notesModalLid]) actionsState[notesModalLid] = {{ action: null, reason: '', notes: [], timestamp: new Date().toISOString() }};
    if (!actionsState[notesModalLid].notes) actionsState[notesModalLid].notes = [];
    actionsState[notesModalLid].notes.push({{ author, text, timestamp: new Date().toISOString() }});
    document.getElementById('note-text').value = '';
    renderNotesList(); applyActionsToCards();
  }} catch (e) {{ alert('Not eklenemedi: ' + e.message); }}
}});

// ===== GALLERY MODAL =====
let lightboxImages = []; let lightboxIndex = 0;
function showLightboxAt(idx) {{
  if (!lightboxImages.length) return;
  if (idx < 0) idx = lightboxImages.length - 1;
  if (idx >= lightboxImages.length) idx = 0;
  lightboxIndex = idx;
  document.getElementById('gallery-lightbox-img').src = lightboxImages[idx];
  document.getElementById('gallery-lightbox-counter').textContent = (idx+1) + ' / ' + lightboxImages.length;
}}
function openLightbox(images, idx) {{ lightboxImages = images; showLightboxAt(idx); document.getElementById('gallery-lightbox').classList.add('visible'); }}
function closeLightbox() {{ document.getElementById('gallery-lightbox').classList.remove('visible'); }}
function openGalleryModal(buildingName, images) {{
  document.getElementById('gallery-modal-title-text').textContent = '📷 ' + buildingName + ' — ' + images.length + ' fotoğraf';
  const grid = document.getElementById('gallery-grid');
  grid.innerHTML = images.map((url, i) => '<img src="' + url + '" alt="Fotoğraf ' + (i+1) + '" loading="lazy" data-idx="' + i + '">').join('');
  grid.querySelectorAll('img').forEach(img => {{
    img.addEventListener('click', () => openLightbox(images, parseInt(img.dataset.idx, 10) || 0));
  }});
  document.getElementById('gallery-modal').classList.add('visible');
}}
document.getElementById('gallery-close').addEventListener('click', () => document.getElementById('gallery-modal').classList.remove('visible'));
document.getElementById('gallery-modal').addEventListener('click', e => {{ if (e.target.id === 'gallery-modal') document.getElementById('gallery-modal').classList.remove('visible'); }});
document.getElementById('gallery-lightbox-close').addEventListener('click', closeLightbox);
document.getElementById('gallery-lightbox-prev').addEventListener('click', e => {{ e.stopPropagation(); showLightboxAt(lightboxIndex - 1); }});
document.getElementById('gallery-lightbox-next').addEventListener('click', e => {{ e.stopPropagation(); showLightboxAt(lightboxIndex + 1); }});
document.getElementById('gallery-lightbox').addEventListener('click', e => {{ if (e.target.id === 'gallery-lightbox') closeLightbox(); }});
document.addEventListener('keydown', e => {{
  const lbOpen = document.getElementById('gallery-lightbox').classList.contains('visible');
  const galOpen = document.getElementById('gallery-modal').classList.contains('visible');
  if (lbOpen) {{
    if (e.key === 'ArrowLeft') {{ e.preventDefault(); showLightboxAt(lightboxIndex - 1); }}
    else if (e.key === 'ArrowRight') {{ e.preventDefault(); showLightboxAt(lightboxIndex + 1); }}
    else if (e.key === 'Escape') {{ e.preventDefault(); closeLightbox(); }}
  }} else if (galOpen && e.key === 'Escape') {{ document.getElementById('gallery-modal').classList.remove('visible'); }}
}});

// (Eski setupToggle() — yukarıdaki TOGGLE_IDS forEach ile çakışıp .active'i siliyordu, kaldırıldı.)
document.getElementById('refresh-actions')?.addEventListener('click', fetchActions);

// Initial render
applyFiltersAndSort();
fetchActions();
</script>
</body>
</html>
'''

    OUT_HTML.write_text(HEAD + body)
    SHORTLIST_HTML = Path("/home/borsa/projects/dubai-search/homes/frontend/shortlist/index.html")
    SHORTLIST_HTML.parent.mkdir(parents=True, exist_ok=True)
    SHORTLIST_HTML.write_text(HEAD + body)
    (Path("/home/borsa/projects/dubai-search/homes/data/parsed") / "scored.json").write_text(
        json.dumps({"metadata": data["metadata"], "listings": scored}, indent=2, ensure_ascii=False)
    )

    print(f"✓ Panel yazıldı: {OUT_HTML}")
    print(f"✓ Shortlist sayfası: {SHORTLIST_HTML}")
    print(f"  {len(scored)} ilan render edildi")
    print(f"  HTML boyut: {OUT_HTML.stat().st_size:,} byte ({OUT_HTML.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
