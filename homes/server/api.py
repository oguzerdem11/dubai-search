#!/usr/bin/env python3
"""
Dubai Home Search — Aksiyon API
=================================
3 aksiyon: humeyra-eledi, oguz-eledi, shortlist
Tek master JSON: data/actions.json
"""

import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Lock
from urllib.parse import urlparse

ROOT = "/home/borsa/projects/dubai-search/homes"
ACTIONS_FILE = os.path.join(ROOT, "data", "actions.json")
HOST = "127.0.0.1"
PORT = 8766

_lock = Lock()


def _read_actions() -> dict:
    if not os.path.exists(ACTIONS_FILE):
        return {}
    try:
        with open(ACTIONS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _write_actions(data: dict) -> None:
    tmp = ACTIONS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, ACTIONS_FILE)


VALID_PERSONAS = {"humeyra", "oguz", "bilge", "sena"}
VALID_STATES = {"eledi", "kararsiz", "begendi", "shortlist"}
# 4 persona × 4 state = 16 yeni key + legacy alias'lar
VALID_ACTIONS = {f"{p}-{s}" for p in VALID_PERSONAS for s in VALID_STATES} | {
    "shortlist", "kararsiz", "hum-favori", "yenge-begendi",  # legacy
}
VALID_NOTE_AUTHORS = {"humeyra", "oguz", "bilge", "sena"}

# Legacy → yeni mapping (geri uyumluluk)
LEGACY_MAP = {
    "shortlist": ["humeyra-shortlist", "oguz-shortlist"],
    "kararsiz": ["humeyra-kararsiz", "oguz-kararsiz"],
    "hum-favori": ["humeyra-begendi"],
    "yenge-begendi": ["sena-begendi"],
}


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_cors(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "3600")
        self.end_headers()

    def do_OPTIONS(self) -> None:
        self._send_cors()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/api/actions", "/dubai-homes/api/actions"):
            with _lock:
                actions = _read_actions()
            self._send_json(200, {"actions": actions})
        elif path in ("/api/health", "/dubai-homes/api/health"):
            self._send_json(200, {"ok": True, "ts": datetime.now(timezone.utc).isoformat()})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length <= 0 or length > 8192:
            self._send_json(400, {"error": "invalid body size"})
            return

        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid json"})
            return

        if path in ("/api/action", "/dubai-homes/api/action"):
            return self._handle_action(payload)
        if path in ("/api/note", "/dubai-homes/api/note"):
            return self._handle_note(payload)
        if path in ("/api/note/delete", "/dubai-homes/api/note/delete"):
            return self._handle_note_delete(payload)

        self._send_json(404, {"error": "not found"})

    def _handle_action(self, payload):
        listing_id = payload.get("listing_id")
        action = payload.get("action")  # None = clear all
        mode = payload.get("mode", "toggle")  # toggle | add | remove | set | clear
        reason = (payload.get("reason") or "").strip()[:500]

        if not listing_id or not isinstance(listing_id, str) or len(listing_id) > 64:
            self._send_json(400, {"error": "missing/invalid listing_id"})
            return
        if action is not None and action not in VALID_ACTIONS:
            self._send_json(400, {"error": f"invalid action (expected: {sorted(VALID_ACTIONS)} or null)"})
            return

        # Legacy action → yeni keys'e expand
        target_actions = []
        if action:
            target_actions = LEGACY_MAP.get(action, [action])

        with _lock:
            actions = _read_actions()
            entry = actions.get(listing_id) or {}
            # Yeni format'a migrate (lazy)
            if "actions" not in entry:
                old_a = entry.get("action")
                if old_a:
                    entry["actions"] = LEGACY_MAP.get(old_a, [old_a])
                else:
                    entry["actions"] = []
                entry.pop("action", None)

            cur = set(entry.get("actions", []))
            if action is None or mode == "clear":
                cur = set()
            elif mode == "toggle":
                for t in target_actions:
                    if t in cur: cur.discard(t)
                    else: cur.add(t)
            elif mode == "add":
                for t in target_actions: cur.add(t)
            elif mode == "remove":
                for t in target_actions: cur.discard(t)
            elif mode == "set":
                cur = set(target_actions)

            entry["actions"] = sorted(cur)
            entry["reason"] = reason
            entry["timestamp"] = datetime.now(timezone.utc).isoformat()
            entry.setdefault("notes", [])

            if not entry["actions"] and not entry.get("notes"):
                actions.pop(listing_id, None)
            else:
                actions[listing_id] = entry
            _write_actions(actions)
        self._send_json(200, {"ok": True, "listing_id": listing_id, "actions": entry.get("actions", [])})

    def _handle_note(self, payload):
        listing_id = payload.get("listing_id")
        author = (payload.get("author") or "").lower().strip()
        text = (payload.get("text") or "").strip()[:1500]

        if not listing_id or not isinstance(listing_id, str) or len(listing_id) > 64:
            self._send_json(400, {"error": "missing/invalid listing_id"})
            return
        if author not in VALID_NOTE_AUTHORS:
            self._send_json(400, {"error": f"invalid author (expected: {sorted(VALID_NOTE_AUTHORS)})"})
            return
        if not text:
            self._send_json(400, {"error": "note text empty"})
            return

        with _lock:
            actions = _read_actions()
            entry = actions.get(listing_id, {"action": None, "reason": "", "notes": [], "timestamp": datetime.now(timezone.utc).isoformat()})
            if "notes" not in entry:
                entry["notes"] = []
            entry["notes"].append({
                "author": author,
                "text": text,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            actions[listing_id] = entry
            _write_actions(actions)
        self._send_json(200, {"ok": True, "listing_id": listing_id, "note_count": len(entry["notes"])})

    def _handle_note_delete(self, payload):
        listing_id = payload.get("listing_id")
        index = payload.get("index")

        if not listing_id or not isinstance(listing_id, str):
            self._send_json(400, {"error": "missing listing_id"})
            return
        if not isinstance(index, int) or index < 0:
            self._send_json(400, {"error": "invalid index"})
            return

        with _lock:
            actions = _read_actions()
            entry = actions.get(listing_id)
            if not entry or "notes" not in entry or index >= len(entry["notes"]):
                self._send_json(404, {"error": "note not found"})
                return
            entry["notes"].pop(index)
            # Eğer no action ve no notes → entry sil
            if not entry["notes"] and not entry.get("action"):
                actions.pop(listing_id, None)
            else:
                actions[listing_id] = entry
            _write_actions(actions)
        self._send_json(200, {"ok": True, "remaining": len(entry.get("notes", []))})

    def log_message(self, format, *args) -> None:
        return  # suppress access log


def main() -> None:
    os.makedirs(os.path.dirname(ACTIONS_FILE), exist_ok=True)
    if not os.path.exists(ACTIONS_FILE):
        _write_actions({})

    server = HTTPServer((HOST, PORT), Handler)
    print(f"Dubai Action API listening on {HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
