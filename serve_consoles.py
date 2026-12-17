#!/usr/bin/env python3
"""Live-console bridge: tails the voice-relay log, pushes parsed events to console.html.

Run on the demo Mac:  ./serve_consoles.py
Then open console.html (double-click, or http://127.0.0.1:8877/ from any device
that can reach this Mac). Parse rules: server.py's marker lines → SSE.

Markers (from server.py):
    [emma] <full text>          → words Sinch will speak → TTS row (full text, decoded)
    STT → '<transcript>'        → caller's words → STT row
    [(N.NNs) LLM turn complete] → close the pending LLM row (latency + tokens attach)
    [LLM usage] {…}             → tokens; stashed for the next turn-complete row
"""
import ast
import json
import os
import queue
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = os.environ.get("RELAY_LOG", os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "voice-relay.log"))
PORT = int(os.environ.get("CONSOLE_PORT", "8877"))
HOST = os.environ.get("CONSOLE_HOST", "127.0.0.1")  # localhost only by default; no auth
HERE = os.path.dirname(os.path.abspath(__file__))

CLIENTS: "list[queue.Queue]" = []
STATE = {"lat_open": None, "usage": None}
LAST_ROWS: list = []


def _dec(s: str) -> str:
    """Decode wire escapes so the screen says what Emma says (uXXXX, n, quotes)."""
    try:
        if "\\u" in s or "\\n" in s:
            s = s.encode().decode("unicode_escape")
    except Exception:
        pass
    return s.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def parse(line: str):
    line_r = line.rstrip("\n")
    ts = time.strftime("%H:%M:%S")

    m = re.search(r"\[emma\]\s*(.*)$", line_r)
    if m:
        raw=m.group(1).strip()
        try: txt=json.loads(raw)  # new format: one JSON-escaped, untruncated physical line
        except Exception: txt=_dec(raw.strip("'\""))  # legacy marker compatibility
        return {"ts": ts, "kind": "TTS", "text": "Emma speaks: " + txt}

    m = re.search(r"\[caller\]\s*(.*)$", line_r)
    if m:
        raw=m.group(1).strip()
        try: stt=json.loads(raw)
        except Exception: stt=_dec(raw.strip("'\""))
        STATE["lat_open"] = time.perf_counter()
        return {"ts": ts, "kind": "STT", "text": stt}

    # Legacy relay log lines still in the file before a restart.
    m = re.search(r"STT →\s*'(.*)'\s*$", line_r) or re.search(r"STT →\s*(.+)$", line_r)
    if m:
        _stt = _dec(m.group(1)).strip().strip("'\"")
        STATE["lat_open"] = time.perf_counter()
        return {"ts": ts, "kind": "STT", "text": _stt}

    m = re.search(r"\[LLM usage\]\s*(\{.*\})", line_r)
    if m:
        try:
            STATE["usage"] = ast.literal_eval(m.group(1))
        except Exception:
            pass
        return None

    m = re.search(r"\[\((\d+\.\d+)s\) LLM turn complete", line_r)
    if m:
        lat = m.group(1)
        u = STATE.pop("usage", None)
        tok = u.get("output_tokens") if isinstance(u, dict) else None
        return {"ts": ts, "kind": "LLM", "text": "model answered → spoken below",
                "lat": lat + "s", "latS": float(lat),
                "tok": (str(tok) if tok else None), "tokN": (tok if isinstance(tok, int) else None)}

    if "Connected:" in line_r:
        return {"ts": ts, "kind": "CONNECT", "text": "new relay session — call connecting"}
    if '"command": "answer"' in line_r:
        return {"ts": ts, "kind": "CONNECT", "text": "relay answered the call"}
    if "interrupt-detect" in line_r:
        return {"ts": ts, "kind": "BARGE", "text": "⚡ barge-in — caller interrupted TTS"}
    if "textPlaybackStart" in line_r:
        return None  # the [emma] row already shows the words; playback ticks are noise
    if "textPlaybackStop" in line_r:
        return {"ts": ts, "kind": "EVENT", "text": "Emma finished speaking"}
    if "dtmf" in line_r:
        return {"ts": ts, "kind": "EVENT", "text": "keypad tone received"}
    if "Session ended" in line_r:
        return {"ts": ts, "kind": "SYS", "text": "call session ended"}
    if "Connection closed" in line_r:
        return None  # paired with Session ended — one row, not two
    return None


def broadcast(obj: dict):
    data = json.dumps(obj)
    dead = []
    for q in CLIENTS:
        try:
            q.put_nowait(f"data: {data}\n\n")
        except Exception:
            dead.append(q)
    for q in dead:
        if q in CLIENTS:
            CLIENTS.remove(q)


class H(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # silence request logging
        pass

    def do_GET(self):
        if self.path == "/events":
            q: "queue.Queue" = queue.Queue()
            CLIENTS.append(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                q.put(json.dumps({"kind": "snapshot", "rows": LAST_ROWS[-80:]}) + "\n\n")
                while True:
                    try:
                        chunk = q.get(timeout=0.3)
                    except queue.Empty:
                        chunk = None
                    if chunk:
                        self.wfile.write(chunk.encode())
                    self.wfile.flush()
                    time.sleep(0.05)
            except Exception:
                if q in CLIENTS:
                    CLIENTS.remove(q)
        elif self.path in ("/", "/console.html"):
            try:
                with open(os.path.join(HERE, "console.html"), "rb") as f:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(f.read())
            except FileNotFoundError:
                self.send_error(404)
        else:
            self.send_error(404)


def tail():
    # Self-healing: if the log file is missing (cleanup tools, log rotation),
    # wait for it instead of dying silently — a dead tail thread means the
    # console stays "Live" but shows no rows.
    while True:
        try:
            with open(LOG, "r", errors="replace") as f:
                f.seek(0, 2)
                while True:
                    line = f.readline()
                    if not line:
                        time.sleep(0.3)
                        continue
                    ev = parse(line)
                    if ev:
                        LAST_ROWS.append(ev)
                        del LAST_ROWS[:-200]
                        broadcast(ev)
        except FileNotFoundError:
            print(f"[!] log missing ({LOG}) — waiting for it to reappear…")
            time.sleep(2)
        except Exception as e:
            print(f"[!] tail error: {e} — restarting tail")
            time.sleep(2)


if __name__ == "__main__":
    threading.Thread(target=tail, daemon=True).start()
    print(f"[*] Console bridge on http://{HOST}:{PORT}  (serving console.html, tailing {LOG})")
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()