"""Heuristic extraction of developer + year_built from building_reviews content_text.

Adds fields: developer (str|null), developer_is_emaar (bool), year_built (int|null), year_completed (int|null).
Saves to building_reviews.json (in place). Idempotent — overwrites previous extraction.
"""
import json
import re
from collections import Counter
from pathlib import Path

IN_PATH = Path("building_reviews.json")

# Developer patterns — capture until clause-end words or punctuation (not just any whitespace)
# Inner: [A-Z]word + optional run of capital-words/&/.
_DEV_INNER = r"([A-Z][A-Za-z&\.]+(?:\s+[A-Z][A-Za-z&\.]+){0,4})"
DEV_PATTERNS = [
    re.compile(r"developed by master developer,?\s+" + _DEV_INNER),
    re.compile(r"developed by\s+" + _DEV_INNER),
    re.compile(r"(?:is|was)\s+(?:a\s+)?(?:project|development|residential building|tower) (?:of|by)\s+" + _DEV_INNER),
    re.compile(r"\bproject[s]?\s+by\s+" + _DEV_INNER),
    re.compile(r"(?:built|developed) and (?:owned|managed) by\s+" + _DEV_INNER),
    re.compile(r"\bby\s+" + _DEV_INNER + r"\s+(?:Properties|Developments?|Real Estate|Holdings|Group|Realty)"),
]

# Cleanup: strip trailing junk like "the" / "real" / single words / weird chars
JUNK_TRAIL = re.compile(r"\b(the|a|an|its|this|in|by|with|that|which|and|residential|tower|building|community|complex|district|projects?)$", re.IGNORECASE)

# Known developer normalization (case + trailing fixes)
KNOWN_DEVS = {
    "emaar": "Emaar Properties",
    "emaar properties": "Emaar Properties",
    "emaar development": "Emaar Properties",
    "emaar developments": "Emaar Properties",
    "damac": "DAMAC Properties",
    "damac properties": "DAMAC Properties",
    "nakheel": "Nakheel",
    "nakheel properties": "Nakheel",
    "azizi": "Azizi Developments",
    "azizi developments": "Azizi Developments",
    "azizi development": "Azizi Developments",
    "deyaar": "Deyaar Development",
    "deyaar development": "Deyaar Development",
    "sobha": "Sobha Realty",
    "sobha realty": "Sobha Realty",
    "danube": "Danube Properties",
    "danube properties": "Danube Properties",
    "mag": "MAG Property Development",
    "select group": "Select Group",
    "binghatti": "Binghatti Developers",
    "binghatti developers": "Binghatti Developers",
    "tiger group": "Tiger Properties",
    "tiger properties": "Tiger Properties",
    "samana": "Samana Developers",
    "samana developers": "Samana Developers",
    "dubai properties": "Dubai Properties",
    "dubai properties group": "Dubai Properties",
    "dheeraj": "Dheeraj Group",
    "nshama": "Nshama",
    "ifa": "IFA Hotels & Resorts",
    "meraas": "Meraas",
    "meydan": "Meydan Group",
    "ellington": "Ellington Properties",
    "ellington properties": "Ellington Properties",
    "omniyat": "Omniyat",
    "union properties": "Union Properties",
    "al jaziri": "Al Jaziri",
    "awr properties": "AWR Properties",
    "tecom": "TECOM Group",
}

# Year patterns
YEAR_BUILT_PATTERNS = [
    re.compile(r"(?:was\s+)?(?:completed|finished|delivered|handed over)\s+in\s+(20\d{2}|19\d{2})", re.IGNORECASE),
    re.compile(r"handover (?:in\s+|year[: ]+)\s*(20\d{2})", re.IGNORECASE),
    re.compile(r"(?:built|constructed)\s+in\s+(20\d{2}|19\d{2})", re.IGNORECASE),
    re.compile(r"construction (?:was\s+)?(?:completed|finished)\s+in\s+(20\d{2})", re.IGNORECASE),
    re.compile(r"launched\s+in\s+(20\d{2}|19\d{2})", re.IGNORECASE),
    re.compile(r"opened\s+in\s+(20\d{2}|19\d{2})", re.IGNORECASE),
    re.compile(r"established\s+in\s+(20\d{2}|19\d{2})", re.IGNORECASE),
]


def clean_developer(raw: str) -> str | None:
    if not raw:
        return None
    s = raw.strip().strip(".,;:-")
    # Cut at first period (kills ". It" / ". The" tails)
    if "." in s:
        s = s.split(".")[0].strip()
    # Trim trailing junk words
    while True:
        m = JUNK_TRAIL.search(s)
        if not m:
            break
        s = s[: m.start()].strip().strip(".,;:-")
        if not s:
            return None
    # Min meaningful length
    if len(s) < 3:
        return None
    # Reject if all-lowercase (heuristic miss)
    if s == s.lower():
        return None
    # Normalize via known
    return KNOWN_DEVS.get(s.lower(), s)


def extract_developer(text: str) -> str | None:
    if not text:
        return None
    for pat in DEV_PATTERNS:
        m = pat.search(text)
        if m:
            cleaned = clean_developer(m.group(1))
            if cleaned:
                return cleaned
    return None


def extract_year(text: str) -> int | None:
    if not text:
        return None
    for pat in YEAR_BUILT_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                y = int(m.group(1))
                if 1960 <= y <= 2028:
                    return y
            except Exception:
                pass
    return None


def main():
    data = json.loads(IN_PATH.read_text(encoding="utf-8"))
    buildings = data.get("buildings", [])
    stats = {"with_dev": 0, "with_year": 0, "emaar": 0, "total_ok": 0}
    dev_counter: Counter[str] = Counter()
    year_counter: Counter[int] = Counter()

    for b in buildings:
        if b.get("fetch_status") != "ok":
            continue
        stats["total_ok"] += 1
        text = b.get("content_text") or ""
        dev = extract_developer(text)
        yr = extract_year(text)
        b["developer"] = dev
        b["developer_is_emaar"] = bool(dev and "emaar" in dev.lower())
        b["year_built"] = yr
        if dev:
            stats["with_dev"] += 1
            dev_counter[dev] += 1
        if yr:
            stats["with_year"] += 1
            year_counter[yr] += 1
        if b["developer_is_emaar"]:
            stats["emaar"] += 1

    data["_enriched_at"] = "2026-06-10"
    data["_enrichment_fields"] = ["developer", "developer_is_emaar", "year_built"]
    IN_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Enriched {stats['total_ok']} OK buildings")
    print(f"  with developer: {stats['with_dev']} ({100*stats['with_dev']/max(stats['total_ok'],1):.0f}%)")
    print(f"  with year:      {stats['with_year']} ({100*stats['with_year']/max(stats['total_ok'],1):.0f}%)")
    print(f"  Emaar:          {stats['emaar']}")
    print()
    print("Top 20 developers:")
    for dev, n in dev_counter.most_common(20):
        print(f"  {n:3d}  {dev}")
    print()
    print("Year distribution (top 10):")
    for yr, n in sorted(year_counter.items()):
        print(f"  {yr}: {n}")


if __name__ == "__main__":
    main()
