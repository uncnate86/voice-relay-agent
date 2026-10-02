#!/usr/bin/env bash
# Voice Relay day-of health check — run from 4.1-voice-relay/:   ./check.sh
cd "$(dirname "$0")"
PASS=0; FAIL=0
ok()  { echo "  ✓ $1"; PASS=$((PASS+1)); }
bad() { echo "  ✗ $1"; FAIL=$((FAIL+1)); }

MODEL="$(awk -F= '/^MODEL=/{gsub(/ .*/,"",$2); print $2}' .env)"
FWD_URL="${RELAY_WSS_URL:-wss://YOUR-TUNNEL-ADDRESS}"   # override with your funnel URL

echo "== Voice Relay health check =="
if lsof -nP -iTCP:8765 -sTCP:LISTEN | grep -q python; then ok "server listening on 8765"; else bad "server NOT listening (launchctl kickstart -k gui/\$(id -u)/com.example.voice-relay)"; fi
if tailscale funnel status 2>/dev/null | grep -q "Funnel on"; then ok "funnel on (YOUR-TUNNEL-ADDRESS)"; else bad "funnel OFF — run: tailscale funnel --bg 8765"; fi
if curl -s http://localhost:11434/api/version | grep -q version; then ok "ollama up"; else bad "ollama DOWN — start Ollama"; fi
case "$MODEL" in
  *:cloud) ok "model: $MODEL (cloud-routed — validated by the smoke test below)" ;;
  *) if curl -s http://localhost:11434/api/tags | grep -q "$(echo "$MODEL" | cut -d: -f1)"; then ok "model present: $MODEL"; else bad "model '$MODEL' missing from ollama"; fi ;;
esac
SMOKE_ERR=/tmp/voice-relay-smoke.err
if ./.venv/bin/python ./smoke_test.py "$FWD_URL" 2>"$SMOKE_ERR" | grep -q "SMOKE OK"; then
    ok "end-to-end smoke through funnel"
else
    bad "smoke FAILED — see $SMOKE_ERR"
fi

echo "== $PASS pass, $FAIL fail =="
if [ "$FAIL" -eq 0 ]; then echo "READY FOR THE CALL"; else echo "FIX THE ✗ ABOVE BEFORE THE DEMO"; fi
# console bridge gate (optional — the live-call dashboard)
if curl -s -o /dev/null -m 3 http://127.0.0.1:8877/; then
    ok "console bridge serving (https://YOUR-TUNNEL-ADDRESS/console)"
else
    bad "console DOWN — install its agent: cp launchd/com.example.voice-relay-console.plist.example ~/Library/LaunchAgents/com.example.voice-relay-console.plist && launchctl bootstrap gui/\$(id -u) ~/Library/LaunchAgents/com.example.voice-relay-console.plist"
fi
