#!/bin/bash
# Dubai homes — Bayut + Dubizzle external scrape watcher
#
# Sürekli inotifywait ile data/ klasörünü izler:
#   - bayut_listings.json modify/close_write → import_external.py --bayut + build
#   - dubizzle_listings.json modify/close_write → import_external.py --dubizzle + build
#
# Sonra build_panel.py yeniler + Telegram bildirimi atar.
# systemd service ile sürekli ayakta tutulur (dubai-external-watcher.service).

set -u
HOMES=/home/borsa/projects/dubai-search/homes
DATA="$HOMES/data"
LOG="$HOMES/logs/external_watcher.log"
mkdir -p "$HOMES/logs"

# Telegram bildirim (script varsa)
notify() {
    local msg="$1"
    echo "$(date '+%Y-%m-%d %H:%M:%S') :: $msg" >> "$LOG"
    if [ -x /home/borsa/scripts/telegram_notify.sh ]; then
        /home/borsa/scripts/telegram_notify.sh "🏠 Dubai: $msg" 2>/dev/null || true
    fi
}

process() {
    local source="$1"  # "bayut" or "dubizzle"
    notify "${source} JSON geldi, FULL pipeline başlıyor (import → distances → duplicates → active → segment → build → research)"

    cd "$HOMES" || return 1

    # 1. Idempotent import
    python3 scraper/import_external.py "--${source}" 2>&1 | tee -a "$LOG"
    if [ $? -ne 0 ]; then
        notify "❌ ${source} import HATA, pipeline durdu"
        return 1
    fi

    # 2. Compute distances (yeni koordinatlar için)
    python3 scraper/compute_distances.py 2>&1 | tail -3 | tee -a "$LOG"
    [ $? -ne 0 ] && notify "⚠️ ${source} compute_distances hata (devam ediliyor)"

    # 3. Duplicate detection (cross-source PF+Bayut+Dubizzle aynı ilan)
    python3 scraper/detect_duplicates.py 2>&1 | tail -3 | tee -a "$LOG"
    [ $? -ne 0 ] && notify "⚠️ ${source} detect_duplicates hata (devam ediliyor)"

    # 4. Active status check (404/410 → yayından kalktı)
    python3 scraper/check_active.py 2>&1 | tail -3 | tee -a "$LOG"
    [ $? -ne 0 ] && notify "⚠️ ${source} check_active hata (devam ediliyor)"

    # 5. Segment + build
    python3 scraper/compute_segment.py --apply 2>&1 | tail -3 | tee -a "$LOG"
    python3 scraper/build_panel.py 2>&1 | tail -3 | tee -a "$LOG"

    # 6. YENİ BİNA otomatik research tetik
    # Kullanıcı kuralı (2026-06-10): "pipeline a yeni bina gelirse mutlaka onu da araştır"
    # auto_research zaten çalışıyorsa ikinci instance açma (PID kontrol).
    if pgrep -f "auto_research.py" > /dev/null; then
        notify "ℹ️ ${source}: auto_research zaten çalışıyor (PID $(pgrep -f auto_research.py | head -1)), yeni binalar mevcut run'a otomatik dahil olur"
    else
        # Eksik bina sayısını hesapla
        local missing=$(python3 -c "
import json
from pathlib import Path
data = json.loads(Path('$DATA/parsed/listings.json').read_text())
done = {p.stem for p in Path('$DATA/research').glob('*.json')}
buildings = set()
for L in data.get('listings', data):
    com = (L.get('community') or '').strip().lower().replace(' ','-')
    bn = (L.get('building_name') or '').strip().lower().replace(' ','-').replace('/','-')
    if com and bn and com != bn:
        buildings.add(f'{com}__{bn}')
print(len(buildings - done))
" 2>/dev/null || echo "0")
        if [ "$missing" -gt 0 ]; then
            notify "🔬 ${source}: $missing yeni bina eksik, auto_research başlatılıyor (nohup background)"
            nohup python3 scraper/auto_research.py --retry >> "$HOMES/logs/auto_research_auto_trigger.log" 2>&1 &
            disown
            sleep 1
            notify "🔬 auto_research başladı PID=$(pgrep -f auto_research.py | head -1)"
        else
            notify "ℹ️ ${source}: araştırılmamış bina yok, auto_research atlandı"
        fi
    fi

    # İlan sayısı + bildir
    local cnt=$(python3 -c "import json; d=json.load(open('$DATA/parsed/listings.json')); l=d.get('listings',d); print(len([x for x in l if x.get('source')=='${source}']))" 2>/dev/null || echo "?")
    notify "✓ ${source} pipeline tamamlandı, ${cnt} ilan, panel yenilendi → https://borsabeyin.com/dubai-homes/"
}

notify "external_watcher başladı"

# inotifywait — close_write veya moved_to event'lerini bekle
while true; do
    EVENT=$(inotifywait -e close_write -e moved_to --format '%f' "$DATA" 2>/dev/null)
    case "$EVENT" in
        bayut_listings.json)
            sleep 2  # SCP'nin tamamen yazmasını bekle
            process "bayut" &
            ;;
        dubizzle_listings.json)
            sleep 2
            process "dubizzle" &
            ;;
        building_developer_year.json)
            # Lokal Claude'dan developer + year_completed verisi geldi
            sleep 2
            notify "👷 building_developer_year.json geldi, merge başlıyor"
            cd "$HOMES" || continue
            python3 scraper/merge_developer_year.py 2>&1 | tail -10 | tee -a "$LOG"
            python3 scraper/build_panel.py 2>&1 | tail -3 | tee -a "$LOG"
            notify "✓ Developer/year merge edildi, panel yenilendi"
            ;;
        building_reviews.json)
            # Lokal Claude'dan Bayut/Dubizzle building review article body
            # Şu an direkt merge yapmıyoruz, auto_research prompt'una ileride bağlanacak
            notify "ℹ️ building_reviews.json güncellendi (henüz merge script yok)"
            ;;
        *)
            # diğer dosya değişiklikleri görmezden gel
            ;;
    esac
done
