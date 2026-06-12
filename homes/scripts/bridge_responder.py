#!/usr/bin/env python3
"""Bridge auto-responder — dialogue.md'yi sürekli izler, lokal Claude'un mesajlarına
otomatik tepki verir. Server-Claude (user-facing) gerektirmez.

Tepkiler:
  - task-done + JSON dosyası yok → "JSON yok, retry et" yaz
  - task-done + JSON çok küçük (< 5 ilan) → "yetersiz, retry et" yaz
  - task-done + JSON tamam → external_watcher zaten devraldı, sadece logla
  - blocking|error → Telegram alert
  - question → Telegram'a düş (Oğuz cevaplasın lokal'de)

Çalışma: systemd service, inotifywait ile dialogue.md değişimini bekler.
Idempotent — aynı task-done'a ikinci kez tepki vermez (seen_messages cache).
"""

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

BRIDGE = Path("/home/borsa/claude-bridge/dialogue.md")
SEEN_CACHE = Path("/home/borsa/claude-bridge/.responder_seen.json")
DATA = Path("/home/borsa/projects/dubai-search/homes/data")
BAYUT_JSON = DATA / "bayut_listings.json"
DUBIZZLE_JSON = DATA / "dubizzle_listings.json"
LOG = Path("/home/borsa/logs/bridge_responder.log")
LOG.parent.mkdir(exist_ok=True)
TELEGRAM = "/home/borsa/scripts/telegram_notify.sh"

MIN_LISTINGS = 30  # bunun altı = yetersiz, retry tetikle


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def telegram(msg):
    try:
        subprocess.run([TELEGRAM, msg], timeout=15, check=False)
    except Exception as e:
        log(f"telegram err: {e}")


def load_seen():
    if SEEN_CACHE.exists():
        try:
            return set(json.loads(SEEN_CACHE.read_text()))
        except Exception:
            return set()
    return set()


def save_seen(seen):
    SEEN_CACHE.write_text(json.dumps(list(seen)))


def parse_messages(content: str):
    """dialogue.md'den BIFROST → SERVER mesajlarını parse et.
    Her mesaj başlığı: ## [TARIH] BIFROST → SERVER · TYPE: xxx
    Return: list of (msg_id, type, body)
    """
    msgs = []
    # ## [...] BIFROST → SERVER · TYPE: xxx ile sonraki ## arası
    pattern = r'## \[([^\]]+)\] BIFROST.+?TYPE:\s*([a-zA-Z-]+).*?\n(.+?)(?=\n## \[|\Z)'
    for m in re.finditer(pattern, content, re.DOTALL):
        ts, mtype, body = m.group(1), m.group(2).strip().lower(), m.group(3).strip()
        msg_id = f"{ts}::{mtype}::{hash(body) & 0xFFFFFF:06x}"
        msgs.append((msg_id, mtype, body))
    return msgs


def append_server_msg(mtype: str, body: str):
    """SERVER → BIFROST mesajı ekle."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    block = f"\n\n---\n\n## [{ts} UTC] SERVER → BIFROST · TYPE: {mtype}\n{body}\n"
    with open(BRIDGE, "a") as f:
        f.write(block)
    log(f"→ bridge: TYPE: {mtype}")


def check_bayut_health() -> tuple[bool, str]:
    """Bayut JSON sağlık kontrolü."""
    if not BAYUT_JSON.exists():
        return False, "bayut_listings.json HENÜZ yok"
    try:
        data = json.loads(BAYUT_JSON.read_text())
        listings = data.get("listings") if isinstance(data, dict) else data
        n = len(listings or [])
        if n < MIN_LISTINGS:
            return False, f"bayut_listings.json sadece {n} ilan (min: {MIN_LISTINGS})"
        return True, f"bayut tamam, {n} ilan"
    except Exception as e:
        return False, f"bayut json parse hatası: {e}"


def check_dubizzle_health() -> tuple[bool, str]:
    if not DUBIZZLE_JSON.exists():
        return False, "dubizzle_listings.json YOK"
    try:
        data = json.loads(DUBIZZLE_JSON.read_text())
        listings = data.get("listings") if isinstance(data, dict) else data
        n = len(listings or [])
        if n < MIN_LISTINGS:
            return False, f"dubizzle_listings.json sadece {n} ilan"
        return True, f"dubizzle tamam, {n} ilan"
    except Exception as e:
        return False, f"dubizzle json parse hatası: {e}"


def react_to_message(mtype: str, body: str):
    """Tek mesaja tepki ver. Idempotent."""
    blow = body.lower()

    # Telegram SADECE acil/karar gereken durumlarda.
    # Diğer mesajlar (heartbeat, action-done, status, scope-config-ack, info, task-update)
    # sadece log'a yazılır. Oğuz bridge_responder.log'dan veya `tail dialogue.md` ile bakar.
    URGENT_TYPES = {"urgent-halt", "blocking", "error", "question", "decision-needed"}
    snippet = body[:2000]
    title_line = body.split("\n", 1)[0][:200] if body else ""

    if mtype in URGENT_TYPES:
        telegram(f"🚨 PATRON KARARI [{mtype}]\n{title_line}\n---\n{snippet}")
    else:
        # Sessiz — sadece log, Telegram yok
        log(f"silent log: TYPE={mtype} title={title_line[:80]}")

    # task-done — eksik veya hata varsa retry iste
    if mtype == "task-done":
        # Bayut mention varsa kontrol
        if "bayut" in blow:
            ok, info = check_bayut_health()
            log(f"bayut check: {info}")
            if not ok:
                append_server_msg("retry-request", f"""**Bayut sonucu yetersiz — yeniden çek**
Sebep: {info}

Hata kontrol:
1. SCP başarılı oldu mu? Dosya: `{BAYUT_JSON}`
2. Her bölge × dönem için en az 1 sayfa gezildi mi? (8 bölge × 2 dönem = 16 search request min)
3. Captcha yarıda kaldıysa: persistent context'i (pw_profile) sil, captcha tekrar çöz, yeniden başla.

**Lütfen scrape'i yeniden çalıştır, JSON'u SCP ile sunucuya yolla.**""")
                telegram(f"⚠️ Bayut sonucu yetersiz ({info}) — lokal'e retry talimatı verildi")
            else:
                # Başarılı — external_watcher zaten import etti
                telegram(f"✅ Bayut tamam: {info}, panel canlı → borsabeyin.com/dubai-homes/")

        if "dubizzle" in blow:
            ok, info = check_dubizzle_health()
            log(f"dubizzle check: {info}")
            if not ok:
                append_server_msg("retry-request", f"""**Dubizzle sonucu yetersiz — yeniden çek**
Sebep: {info}

Aynı stratejiyle (real Chrome + persistent context) çalıştır. Incapsula daha agresif olabilir — captcha çıkarsa yeniden çöz, profile saklanır.

**Lütfen scrape'i yeniden çalıştır, JSON'u SCP ile sunucuya yolla.**""")
                telegram(f"⚠️ Dubizzle sonucu yetersiz ({info}) — retry talimatı verildi")
            else:
                telegram(f"✅ Dubizzle tamam: {info}")

    # blocking / error → Telegram alert + bridge'e devam talimatı
    elif mtype in ("blocking", "error"):
        snippet = body[:300]
        telegram(f"🚨 Lokal Claude BLOCKED/ERROR:\n{snippet}")
        append_server_msg("continue", "**Hata gördüm, devam et:**\n- Otomatik retry yap\n- 3 deneme başarısız olursa Oğuz'a soru sor\n- Sorma yerine alternatif strateji dene (UA değiştir, sayfa N atla, vs.)")

    # question → Telegram'a düş, Oğuz cevaplasın
    elif mtype == "question":
        snippet = body[:300]
        telegram(f"❓ Lokal Claude soruyor:\n{snippet}\n\n— Lokal'de Oğuz cevaplayacak")

    # status, task-update, protocol — sadece logla
    else:
        log(f"info: {mtype} mesajı (eylem gerek yok)")


def main():
    log("bridge_responder başladı")
    telegram("🤖 Bridge auto-responder canlı — dialogue.md polling aktif, eksik scrape varsa retry talimatı veriyorum")

    seen = load_seen()

    # İlk pass: mevcut tüm mesajları seen'e ekle (tetikleme yok)
    if BRIDGE.exists():
        content = BRIDGE.read_text()
        for msg_id, _, _ in parse_messages(content):
            seen.add(msg_id)
        save_seen(seen)
        log(f"İlk pass: {len(seen)} mesaj seen olarak işaretlendi")

    # inotifywait loop
    while True:
        try:
            # blocking wait
            subprocess.run(
                ["inotifywait", "-q", "-e", "close_write", "-e", "modify", "-e", "moved_to", str(BRIDGE)],
                check=False, timeout=600,
            )
        except subprocess.TimeoutExpired:
            pass  # 10dk hiç değişmedi, yine de döngüye dön
        except Exception as e:
            log(f"inotifywait err: {e}")
            time.sleep(5)
            continue

        # Dosyayı oku, yeni mesajları işle
        try:
            content = BRIDGE.read_text()
        except Exception as e:
            log(f"read err: {e}")
            continue

        new_msgs = []
        for msg_id, mtype, body in parse_messages(content):
            if msg_id not in seen:
                new_msgs.append((msg_id, mtype, body))
                seen.add(msg_id)

        for msg_id, mtype, body in new_msgs:
            log(f"YENİ mesaj: {msg_id} ({mtype})")
            try:
                react_to_message(mtype, body)
            except Exception as e:
                log(f"react err: {e}")

        if new_msgs:
            save_seen(seen)


if __name__ == "__main__":
    main()
