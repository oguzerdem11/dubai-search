#!/bin/bash
# Dubai Home Search — günlük tam pipeline
# Cron: her gün 01:00 Türkiye saati (0 1 * * *)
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
#  10. diff_segments    — segment delta + history snapshot append (Telegram mesajı buradan)
#
# Çıktı: /home/borsa/projects/dubai-search/homes/logs/daily_<tarih>.log
# Telegram: yeni ilan/bina + yükselen/düşen/yeni/kalkan binalar + dağılım
# History: data/segment_history.jsonl (her gün bir satır, diff baseline)

set -u  # set -e KULLANMA — bir adım hatalı olsa diğerleri çalışsın
cd /home/borsa/projects/dubai-search/homes

DATE=$(date +%Y%m%d_%H%M%S)
LOG="logs/daily_${DATE}.log"
mkdir -p logs

exec > >(tee -a "$LOG") 2>&1

echo "════════════════════════════════════════"
echo "Dubai Home Daily Pipeline — $(date '+%Y-%m-%d %H:%M:%S')"
echo "════════════════════════════════════════"

# Segment delta artık data/segment_history.jsonl üzerinden hesaplanıyor
# (scraper/diff_segments.py — son snapshot baseline, bugün AFTER ile karşılaştırılır)

INITIAL_TOTAL=$(python3 -c "import json; d=json.load(open('data/parsed/scored.json')); print(len(d.get('listings',d)))" 2>/dev/null || echo "0")
INITIAL_BUILDINGS=$(ls data/research/*.json 2>/dev/null | wc -l)
echo "Başlangıç: ${INITIAL_TOTAL} ilan, ${INITIAL_BUILDINGS} bina research"

echo ""
echo "[1/10] scrape_all (PF 8 bölge)..."
python3 scraper/scrape_all.py 2>&1 | tail -3

echo ""
echo "[2/10] parse..."
python3 scraper/parse.py 2>&1 | tail -2

echo ""
echo "[2.5/10] check_active (PF 404/410 → yayından kalkmış işaretle, build_panel render dışı bırakır)..."
python3 scraper/check_active.py 2>&1 | tail -3

echo ""
echo "[3/10] import_dubizzle (idempotent)..."
python3 scraper/import_dubizzle.py 2>&1 | tail -3

echo ""
echo "[4/10] auto_research (yeni binalar + boş kalanları retry — Claude CLI)..."
python3 scraper/auto_research.py --retry 2>&1 | tail -5

echo ""
echo "[5/10] compute_distances..."
python3 scraper/compute_distances.py 2>&1 | tail -3

echo ""
echo "[6/10] detect_duplicates..."
python3 scraper/detect_duplicates.py 2>&1 | tail -2

echo ""
echo "[7/10] photo_duplicate (pHash)..."
timeout 600 python3 scraper/photo_duplicate.py 2>&1 | tail -3 || echo "  photo_duplicate timeout veya hata, devam"

echo ""
echo "[8/10] compute_segment --apply..."
python3 scraper/compute_segment.py --apply 2>&1 | tail -3

echo ""
echo "[9/10] build_panel..."
python3 scraper/build_panel.py 2>&1 | tail -3

# Bitiş durumu
FINAL_TOTAL=$(python3 -c "import json; d=json.load(open('data/parsed/scored.json')); print(len(d.get('listings',d)))" 2>/dev/null || echo "0")
FINAL_BUILDINGS=$(ls data/research/*.json 2>/dev/null | wc -l)
NEW_LISTINGS=$((FINAL_TOTAL - INITIAL_TOTAL))
NEW_BUILDINGS=$((FINAL_BUILDINGS - INITIAL_BUILDINGS))

# Segment delta + history snapshot — diff_segments.py
# JSON çıktısını log'a yaz (debug için), telegram metnini değişkene al
echo ""
echo "[10/10] diff_segments (segment delta + history)..."
python3 scraper/diff_segments.py --format json 2>&1 | tail -50

TELEGRAM_MSG=$(NEW_LISTINGS="$NEW_LISTINGS" \
    python3 scraper/diff_segments.py --dry-run --format telegram 2>/dev/null)
# Not: --dry-run kullanıyoruz çünkü yukarıdaki json çağrısı zaten snapshot'ı yazdı

echo ""
echo "════════════════════════════════════════"
echo "BİTTİ — $(date '+%Y-%m-%d %H:%M:%S')"
echo "  Toplam ilan: ${INITIAL_TOTAL} → ${FINAL_TOTAL} (+${NEW_LISTINGS})"
echo "  Toplam bina: ${INITIAL_BUILDINGS} → ${FINAL_BUILDINGS} (+${NEW_BUILDINGS})"
echo "  (Detaylı segment delta yukarıdaki JSON'a bak)"
echo "════════════════════════════════════════"

# Telegram bildirim (segment delta + dağılım — diff_segments.py'dan)
if [ -f /home/borsa/scripts/notify-telegram.sh ] && [ -n "$TELEGRAM_MSG" ]; then
    /home/borsa/scripts/notify-telegram.sh "$TELEGRAM_MSG" 2>/dev/null || true
fi
