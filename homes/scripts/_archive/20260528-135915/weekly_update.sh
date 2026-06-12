#!/bin/bash
# Haftalık Dubai ev arama güncellemesi — Pazartesi 01:00 cron
# 1. PF scrape (yeni ilan)
# 2. Parse + Dubizzle import + distances + duplicates
# 3. Yeni binalar için auto_research (Claude CLI)
# 4. Segment hesabı + panel rebuild
# 5. Telegram bildirim

set -e
PROJECT=/home/borsa/projects/dubai-home-search
LOG_DIR=$PROJECT/logs
TS=$(date +%Y%m%d_%H%M%S)
LOG=$LOG_DIR/weekly_${TS}.log

cd $PROJECT
echo "=== Weekly update başladı: $(date) ===" | tee -a $LOG

# 1. PF scrape (8 bölge — Marina, JBR, Bluewaters, JLT, Business Bay, Downtown, City Walk, Palm)
echo "[1/6] PF scrape..." | tee -a $LOG
python3 scraper/scrape_all.py >> $LOG 2>&1 || echo "scrape_all failed (continuing)" | tee -a $LOG

# 2. Parse
echo "[2/6] Parse..." | tee -a $LOG
python3 scraper/parse.py >> $LOG 2>&1

# 3. Dubizzle (idempotent — hardcoded liste)
echo "[3/6] Dubizzle import..." | tee -a $LOG
python3 scraper/import_dubizzle.py >> $LOG 2>&1 || true

# 4. Distances (yeni koordlar için)
echo "[4/6] OSRM distances..." | tee -a $LOG
python3 scraper/compute_distances.py >> $LOG 2>&1 || true

# 5. Yeni binalar için auto-research (Claude CLI)
echo "[5/6] Auto-research yeni binalar..." | tee -a $LOG
python3 scraper/auto_research.py >> $LOG 2>&1 || true

# 6. Duplicates + segment + build
echo "[6/6] Duplicates + segment + build..." | tee -a $LOG
python3 scraper/detect_duplicates.py >> $LOG 2>&1
python3 scraper/compute_segment.py --apply >> $LOG 2>&1
python3 scraper/build_panel.py >> $LOG 2>&1

# Özet rakamlar
TOTAL_LISTINGS=$(python3 -c "import json; d=json.load(open('data/parsed/scored.json')); print(len(d.get('listings',d)))")
TOTAL_RESEARCH=$(ls data/research/*.json | wc -l)
echo "" | tee -a $LOG
echo "Bitti: $(date)" | tee -a $LOG
echo "Toplam ilan: $TOTAL_LISTINGS | Bina research: $TOTAL_RESEARCH" | tee -a $LOG

# Telegram bildirim (eğer notify-telegram.sh varsa)
if [ -x /home/borsa/scripts/notify-telegram.sh ]; then
  /home/borsa/scripts/notify-telegram.sh "🏠 Dubai panel güncellendi: $TOTAL_LISTINGS ilan, $TOTAL_RESEARCH bina research. Log: $LOG" >> $LOG 2>&1 || true
fi

exit 0
