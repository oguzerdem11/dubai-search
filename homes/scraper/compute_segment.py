#!/usr/bin/env python3
"""Otomatik segment hesabı — auto-segmenting.

Kural seti (Oğuz + Hümeyra önceliklerine göre):

1. SMELL HARD GATE
   - smell_pest <= 3 → ELENDİ (başka hesap yok)
   - smell_pest == 4 + red flag içinde drenaj/küf/koku/böcek keyword → max ORTA
   - smell_pest == 4 + smell red flag yok → max GÜÇLÜ (EN-GÜÇLÜ değil)

2. AGGREGATE PUAN
   - scores_mean = mean(scores 6 boyut: parking, pets, smell_pest, courier, liveliness, demographics)
   - pf_mean = mean(pf_breakdown 7 boyut: maint, staff, gym, child, peace, traffic, guest_parking)
   - aggregate = 0.6 * scores_mean + 0.4 * pf_mean

3. TIER DOWN
   - Non-smell red flag sayısı >= 2 → tier 1 basamak ↓

4. ESIKLER (placeholder — sen seçeceksin):
   - >= T1 → EN GÜÇLÜ
   - >= T2 → GÜÇLÜ
   - >= T3 → ORTA-İYİ
   - >= T4 → ORTA
   - <  T4 → ZAYIF
"""
import json
import glob
from pathlib import Path

KW_SMELL = [
    'drenaj','drain','koku','smell','küf','mold','böcek','pest',
    'hamamböcek','cockroach','sewage','kanalizasyon','rutubet','damp',
    'leak','su basıncı','water pressure'
]


def is_smell_flag(flag: dict) -> bool:
    tb = ((flag.get('title') or '') + ' ' + (flag.get('body') or '')).lower()
    return any(k in tb for k in KW_SMELL)


def compute_aggregate(research: dict) -> dict:
    """Return: {smell, smell_red, non_smell_red_count, scores_mean, pf_mean, aggregate, hard_gate, evidence}"""
    scores = research.get('scores') or {}
    score_vals = [v.get('val') for v in scores.values() if isinstance(v, dict) and v.get('val') is not None]
    scores_mean = (sum(score_vals) / len(score_vals)) if score_vals else None

    pf = research.get('pf_breakdown') or {}
    pf_vals = [v for v in pf.values() if isinstance(v, (int, float))]
    pf_mean = (sum(pf_vals) / len(pf_vals)) if pf_vals else None

    smell = (scores.get('smell_pest') or {}).get('val')

    red_flags = [f for f in (research.get('flags') or []) if f.get('kind') == 'red']
    smell_red = any(is_smell_flag(f) for f in red_flags)
    non_smell_red_count = sum(1 for f in red_flags if not is_smell_flag(f))

    # Evidence strength: PF resident review count + 2× high-conf scores
    pf_review_count = (research.get('pf_overall_rating') or {}).get('count') or 0
    high_conf_count = sum(1 for v in scores.values() if isinstance(v, dict) and v.get('conf') == 'high')
    evidence = pf_review_count + 2 * high_conf_count

    # Aggregate
    if scores_mean is not None and pf_mean is not None:
        aggregate = 0.6 * scores_mean + 0.4 * pf_mean
    elif scores_mean is not None:
        aggregate = scores_mean
    elif pf_mean is not None:
        aggregate = pf_mean
    else:
        aggregate = None

    # Hard gate
    hard_gate = None
    if smell is not None and smell <= 3:
        hard_gate = 'ELENDI'

    return {
        'smell': smell,
        'smell_red': smell_red,
        'non_smell_red_count': non_smell_red_count,
        'scores_mean': scores_mean,
        'pf_mean': pf_mean,
        'aggregate': aggregate,
        'hard_gate': hard_gate,
        'evidence': evidence,
        'pf_review_count': pf_review_count,
        'high_conf_count': high_conf_count,
        'red_flag_titles': [(f.get('title') or '?')[:80] for f in red_flags],
    }


def evidence_cap(evidence: int) -> str | None:
    """Kanıt yetersizse hangi tier'dan yukarı çıkamaz."""
    if evidence < 3:
        return 'BILGI-YETERSIZ'
    if evidence < 5:
        return 'ORTA-IYI'
    if evidence < 8:
        return 'GUCLU'
    return None


def tier_from_aggregate(agg: float, thresholds: dict) -> str:
    """thresholds = {'EN-GUCLU': 4.5, 'GUCLU': 4.0, 'ORTA-IYI': 3.5, 'ORTA': 3.0}"""
    if agg is None:
        return 'BILGI-YETERSIZ'
    if agg >= thresholds['EN-GUCLU']:
        return 'EN-GUCLU'
    if agg >= thresholds['GUCLU']:
        return 'GUCLU'
    if agg >= thresholds['ORTA-IYI']:
        return 'ORTA-IYI'
    if agg >= thresholds['ORTA']:
        return 'ORTA'
    return 'ZAYIF'


def downshift(tier: str, n: int = 1) -> str:
    order = ['EN-GUCLU', 'GUCLU', 'ORTA-IYI', 'ORTA', 'ZAYIF']
    if tier not in order:
        return tier
    idx = min(order.index(tier) + n, len(order) - 1)
    return order[idx]


def cap_at(tier: str, max_tier: str) -> str:
    order = ['EN-GUCLU', 'GUCLU', 'ORTA-IYI', 'ORTA', 'ZAYIF']
    if tier not in order or max_tier not in order:
        return tier
    if order.index(tier) < order.index(max_tier):
        return max_tier
    return tier


def segment_for(research: dict, thresholds: dict) -> dict:
    """Tüm kuralları uygula, final segment döndür."""
    m = compute_aggregate(research)

    if m['hard_gate'] == 'ELENDI':
        m['segment'] = 'ELENDI'
        m['reason'] = f"smell_pest={m['smell']} <= 3 (hard gate)"
        return m

    base = tier_from_aggregate(m['aggregate'], thresholds)
    final = base
    reasons = [f"aggregate={m['aggregate']:.2f} → {base}"] if m['aggregate'] is not None else ['no aggregate']

    # smell=4 cap
    if m['smell'] == 4:
        if m['smell_red']:
            final = cap_at(final, 'ORTA')
            reasons.append("smell=4 + smell red flag → cap ORTA")
        else:
            final = cap_at(final, 'GUCLU')
            reasons.append("smell=4 (sınır) → cap GÜÇLÜ (EN-GÜÇLÜ değil)")
    # smell=null cap — smell verisi yoksa EN-GÜÇLÜ'ye giremez (3 kedi için risk bilinmiyor)
    elif m['smell'] is None:
        final = cap_at(final, 'GUCLU')
        reasons.append("smell verisi yok → cap GÜÇLÜ (smell hassasiyeti — EN-GÜÇLÜ olamaz)")

    # Non-smell red flag tier down
    if m['non_smell_red_count'] >= 2:
        final = downshift(final, 1)
        reasons.append(f"{m['non_smell_red_count']} non-smell red flag → tier ↓")

    # Evidence cap — 2026-06-12 Oğuz: yeni bina + premium verified dev varsa cap UYGULAMA
    # ("gerçekten bilgi olmadığına kanaat getirdiysen dipte tutmak haksızlık")
    PREMIUM_DEVS = {"emaar", "damac", "sobha", "nakheel", "meraas", "select group",
                    "select", "ellington", "binghatti", "dubai properties", "azizi"}
    dev_raw = (research.get("developer") or "").strip().lower()
    is_premium = any(p in dev_raw for p in PREMIUM_DEVS)
    is_verified = bool(research.get("verified_dev_year"))
    is_trusted_new = is_premium and is_verified

    ev_cap = evidence_cap(m['evidence'])
    if is_trusted_new and ev_cap == 'BILGI-YETERSIZ':
        final = 'YENI-BINA'
        reasons.append(f"evidence={m['evidence']} ama premium+verified dev → YENİ BİNA segmenti")
    elif ev_cap == 'BILGI-YETERSIZ':
        final = 'BILGI-YETERSIZ'
        reasons.append(f"evidence={m['evidence']} (<3) → BİLGİ YETERSİZ")
    elif ev_cap is not None:
        if is_trusted_new:
            reasons.append(f"evidence={m['evidence']} ama premium+verified dev → cap atlanmadı, bonus")
        else:
            final = cap_at(final, ev_cap)
            reasons.append(f"evidence={m['evidence']} → cap {ev_cap}")

    m['segment'] = final
    m['reason'] = ' | '.join(reasons)
    return m


DEFAULT_THRESHOLDS = {'EN-GUCLU': 4.5, 'GUCLU': 4.0, 'ORTA-IYI': 3.5, 'ORTA': 3.0}


def main(thresholds=None, apply=False):
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS

    files = sorted(glob.glob('/home/borsa/projects/dubai-search/homes/data/research/*.json'))
    results = []
    for fn in files:
        try:
            d = json.load(open(fn))
        except Exception as e:
            print(f"PARSE ERROR {fn}: {e}")
            continue
        m = segment_for(d, thresholds)
        m['building'] = d.get('building_name', Path(fn).stem)
        m['community'] = d.get('community', '')
        m['fn'] = fn
        results.append(m)

        if apply:
            # auto_segment alanını JSON'a yaz
            d['auto_segment'] = {
                'segment': m['segment'],
                'aggregate': round(m['aggregate'], 3) if m['aggregate'] is not None else None,
                'scores_mean': round(m['scores_mean'], 3) if m['scores_mean'] is not None else None,
                'pf_mean': round(m['pf_mean'], 3) if m['pf_mean'] is not None else None,
                'smell': m['smell'],
                'smell_red': m['smell_red'],
                'non_smell_red_count': m['non_smell_red_count'],
                'evidence': m['evidence'],
                'pf_review_count': m['pf_review_count'],
                'high_conf_count': m['high_conf_count'],
                'reason': m['reason'],
                'thresholds': thresholds,
            }
            with open(fn, 'w') as f:
                json.dump(d, f, indent=2, ensure_ascii=False)

    # Sırala: aggregate desc (None'lar sona)
    results.sort(key=lambda x: (x['aggregate'] is None, -(x['aggregate'] or 0)))

    print(f"{'='*100}")
    print(f"{'#':<3} {'BINA':<28} {'BÖLGE':<10} {'AGG':>5} {'SCO':>4} {'PF':>4} {'SMELL':>5} {'RED':>5} {'EV':>4}  →  SEGMENT")
    print(f"{'='*108}")
    for i, m in enumerate(results, 1):
        agg = f"{m['aggregate']:.2f}" if m['aggregate'] is not None else '----'
        sc = f"{m['scores_mean']:.2f}" if m['scores_mean'] is not None else '---'
        pf = f"{m['pf_mean']:.2f}" if m['pf_mean'] is not None else '---'
        smell = m['smell'] if m['smell'] is not None else '?'
        red = f"{1 if m['smell_red'] else 0}+{m['non_smell_red_count']}"
        ev = m['evidence']
        bn = m['building'][:27]
        com = m['community'][:9]
        print(f"{i:<3} {bn:<28} {com:<10} {agg:>5} {sc:>4} {pf:>4} {smell:>5} {red:>5} {ev:>4}  →  {m['segment']}")

    # Özet
    tier_counts = {}
    for m in results:
        tier_counts[m['segment']] = tier_counts.get(m['segment'], 0) + 1
    print(f"\n{'='*60}")
    print(f"ÖZET (eşikler: EN-GUCLU>={thresholds['EN-GUCLU']}, GUCLU>={thresholds['GUCLU']}, ORTA-IYI>={thresholds['ORTA-IYI']}, ORTA>={thresholds['ORTA']})")
    for tier in ['EN-GUCLU', 'GUCLU', 'ORTA-IYI', 'ORTA', 'ZAYIF', 'ELENDI', 'BILGI-YETERSIZ']:
        if tier in tier_counts:
            print(f"  {tier:<18} : {tier_counts[tier]}")


if __name__ == '__main__':
    import sys
    apply = '--apply' in sys.argv
    main(apply=apply)
    if apply:
        print('\n✓ auto_segment alanları yazıldı')
