#!/bin/bash
# Dubai Home Search — haftalık tam pipeline
# Cron: her Pazartesi 01:00 Türkiye saati (UTC 22:00 Pazar)
#
# Akış:
#   1. scrape_all.py    — PF 8 bölge tarayıp yeni HTML çek
#   2. parse.py         — HTML → listings.json
#   3. import_dubizzle  — Dubizzle ilanlarını ekle (idempotent)
#   4. auto_research    — yeni binalar için Claude ile araştırma
#   5. compute_distances — yeni koordlar için OSRM mesafe
#   6. detect_duplicates — bina+BR+banyo+m² + fiyat → grupla
#   7. photo_duplicate  — pHash ile foto-tabanlı duplicate teyidi
#   8. compute_segment  — auto-segment hesapla + JSON'a yaz
#   9. build_panel      — frontend HTML'i üret
#
# Çıktı: /home/borsa/projects/dubai-search/homes/logs/weekly_<tarih>.log
# Telegram bildirim: bitince yeni ilan + yeni bina sayısı

set -u  # set -e KULLANMA — bir adım hatalı olsa diğerleri çalışsın
cd /home/borsa/projects/dubai-search/homes

DATE=$(date +%Y%m%d_%H%M%S)
LOG="logs/weekly_${DATE}.log"
mkdir -p logs

exec > >(tee -a "$LOG") 2>&1

echo "════════════════════════════════════════"
echo "Dubai Home Weekly Pipeline — $(date '+%Y-%m-%d %H:%M:%S')"
echo "════════════════════════════════════════"

# Başlangıç durumu
INITIAL_TOTAL=$(python3 -c "import json; d=json.load(open('data/parsed/scored.json')); print(len(d.get('listings',d)))" 2>/dev/null || echo "0")
INITIAL_BUILDINGS=$(ls data/research/*.json 2>/dev/null | wc -l)
echo "Başlangıç: ${INITIAL_TOTAL} ilan listesi, ${INITIAL_BUILDINGS} bina research"

echo ""
echo "[1/9] scrape_all (PF 8 bölge)..."
python3 scraper/scrape_all.py 2>&1 | tail -3

echo ""
echo "[2/9] parse..."
python3 scraper/parse.py 2>&1 | tail -2

echo ""
echo "[3/9] import_dubizzle (idempotent)..."
python3 scraper/import_dubizzle.py 2>&1 | tail -3

echo ""
echo "[4/9] auto_research (yeni binalar + boş kalanları retry — Claude CLI)..."
# --retry: önceki haftadan boş kalan auto-research'leri arşivleyip tekrar dener
python3 scraper/auto_research.py --retry 2>&1 | tail -5

echo ""
echo "[5/9] compute_distances..."
python3 scraper/compute_distances.py 2>&1 | tail -3

echo ""
echo "[6/9] detect_duplicates..."
python3 scraper/detect_duplicates.py 2>&1 | tail -2

echo ""
echo "[7/9] photo_duplicate (pHash)..."
timeout 600 python3 scraper/photo_duplicate.py 2>&1 | tail -3 || echo "  photo_duplicate timeout veya hata, devam"

echo ""
echo "[8/9] compute_segment --apply..."
python3 scraper/compute_segment.py --apply 2>&1 | tail -3

echo ""
echo "[9/9] build_panel..."
python3 scraper/build_panel.py 2>&1 | tail -3

# Bitiş durumu
FINAL_TOTAL=$(python3 -c "import json; d=json.load(open('data/parsed/scored.json')); print(len(d.get('listings',d)))" 2>/dev/null || echo "0")
FINAL_BUILDINGS=$(ls data/research/*.json 2>/dev/null | wc -l)
NEW_LISTINGS=$((FINAL_TOTAL - INITIAL_TOTAL))
NEW_BUILDINGS=$((FINAL_BUILDINGS - INITIAL_BUILDINGS))

echo ""
echo "════════════════════════════════════════"
echo "BİTTİ — $(date '+%Y-%m-%d %H:%M:%S')"
echo "  Toplam ilan: ${INITIAL_TOTAL} → ${FINAL_TOTAL} (+${NEW_LISTINGS})"
echo "  Toplam bina: ${INITIAL_BUILDINGS} → ${FINAL_BUILDINGS} (+${NEW_BUILDINGS})"
echo "════════════════════════════════════════"

# Auto-research kalitesi (dolu vs boş sayım)
FILLED=$(python3 -c "
import json, glob
n = 0
for f in glob.glob('data/research/*.json'):
    try: d = json.load(open(f))
    except: continue
    s = d.get('scores') or {}
    if sum(1 for v in s.values() if isinstance(v, dict) and v.get('val') is not None) >= 3:
        n += 1
print(n)
" 2>/dev/null || echo "?")

# Telegram bildirim
if [ -f /home/borsa/scripts/notify-telegram.sh ]; then
    /home/borsa/scripts/notify-telegram.sh \
      "🏠 *Dubai Home* haftalık pipeline tamam — $(date '+%d %b %H:%M' )
+${NEW_LISTINGS} yeni ilan · +${NEW_BUILDINGS} yeni bina research
Dolu (≥3/6 score): ${FILLED} bina
Panel: https://borsabeyin.com/dubai-homes/" \
      2>/dev/null || true
fi
