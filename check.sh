#!/usr/bin/env bash
# Voice Relay day-of health check — run from repo root:   ./check.sh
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

RELAY_LOG=logs/voice-relay.log
CONSOLE_LOG=logs/voice-relay-console.log
if [ -s "$RELAY_LOG" ] && grep -q '\[caller\]' "$RELAY_LOG" && grep -q '\[emma\]' "$RELAY_LOG"; then
    ok "relay log present with full caller/STT + Emma/TTS markers";
else
    bad "relay log missing full-text [caller]/[emma] markers — check LaunchAgent output path and logs/ folder";
fi
if [ -s "$CONSOLE_LOG" ]; then
    ok "console bridge log present"
else
    bad "console bridge log missing/empty — check the console LaunchAgent StandardOutPath"
fi
if curl -s -o /dev/null -m 3 http://127.0.0.1:8877/; then
    ok "console bridge serving (https://YOUR-TUNNEL-ADDRESS/console)"
else
    bad "console DOWN — launchctl kickstart -k gui/$(id -u)/com.example.voice-relay-console"
fi

echo "== $PASS pass, $FAIL fail =="
if [ "$FAIL" -eq 0 ]; then echo "READY FOR THE CALL"; else echo "FIX THE ✗ ABOVE BEFORE THE DEMO"; fi
