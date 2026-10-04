#!/usr/bin/env python3
"""Live-console bridge: tails the voice-relay log, pushes parsed events to console.html.

Run on the demo Mac:  ./serve_consoles.py
Then open console.html (double-click, or http://127.0.0.1:8877/ from any device
that can reach this Mac). Parse rules: server.py's enriched log lines → SSE.
"""
import json
import os
import queue
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = os.environ.get("RELAY_LOG", os.path.expanduser("logs/voice-relay.log"))
PORT = int(os.environ.get("CONSOLE_PORT", "8877"))
HERE = os.path.dirname(os.path.abspath(__file__))

CLIENTS: "list[queue.Queue]" = []
STATE = {"llm_start": 0.0, "usage": None}
LAST_ROWS: list = []


def parse(line: str):
    ts_m = re.match(r"\s*\[(\d{2}:\d{2}:\d{2}\.\d{3})\]", line)
    ts = ts_m.group(1) if ts_m else time.strftime("%H:%M:%S")
    if 'command":"connect' in line or "Connected:" in line:
        return {"ts": ts, "kind": "CONNECT", "text": "new relay session — call connecting"}
    m = re.search(r"STT →\s*(.+)", line)
    if m:
        STATE["llm_start"] = time.perf_counter()
        return {"ts": ts, "kind": "STT", "text": m.group(1).strip().strip("'\"")[:300]}
    m = re.search(r"\[\((\d+\.\d+)s\) LLM turn complete[^\]]*\]\s*LLM ←\s*(.+)", line)
    if m:
        u = STATE.pop("usage", None)
        tok = u.get("output_tokens") if isinstance(u, dict) else None
        txt = m.group(2).strip().rstrip("…").strip()
        if txt.startswith('"'):
            txt = txt[1:]
        if txt.endswith('"'):
            txt = txt[:-1]
        txt = txt.replace("\\'", "'").replace('\\"', '"')
        return {"ts": ts, "kind": "LLM", "text": txt[:300],
                "lat": m.group(1) + "s", "latS": float(m.group(1)),
                "tok": (str(tok) if tok else None), "tokN": (tok if isinstance(tok, int) else None)}
    m = re.search(r"\[LLM usage\]\s*(\{.*\})", line)
    if m:
        try:
            import ast
            STATE["usage"] = ast.literal_eval(m.group(1))
        except Exception:
            pass
        return None
    if "WS >>" in line and '"command": "text"' in line:
        m = re.search(r'"text":\s*"(.+?)(?:", |\}$)', line)
        if m:
            return {"ts": ts, "kind": "TTS", "text": ("Emma speaks: " + m.group(1).rstrip("\\"))[:300]}
    if '"command": "answer"' in line:
        return {"ts": ts, "kind": "CONNECT", "text": "relay answered the call"}
    if "textPlaybackStart" in line:
        return {"ts": ts, "kind": "TTS", "text": "TTS playback started"}
    if "textPlaybackStop" in line:
        return {"ts": ts, "kind": "EVENT", "text": "TTS playback finished"}
    if "interrupt" in line:
        return {"ts": ts, "kind": "EVENT", "text": "⚡ barge-in — caller interrupted TTS"}
    if "dtmf" in line:
        return {"ts": ts, "kind": "EVENT", "text": "keypad tone received"}
    if "Session ended" in line or "Connection closed" in line:
        return {"ts": ts, "kind": "SYS", "text": "call session ended"}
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
    def log_message(self, fmt, *args):  # silence request logging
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
    print(f"[*] Console bridge on http://127.0.0.1:{PORT}  (serving console.html, tailing {LOG})")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()