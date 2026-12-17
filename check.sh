#!/usr/bin/env bash
# Voice Relay health check — run from repo root:   ./check.sh
# Tests the local server, the LLM, and the logs. If RELAY_WSS_URL is set (environment
# or .env.sinch), the end-to-end smoke test goes through your public tunnel.
cd "$(dirname "$0")"
PASS=0; FAIL=0
ok()  { echo "  ✓ $1"; PASS=$((PASS+1)); }
bad() { echo "  ✗ $1"; FAIL=$((FAIL+1)); }

read_env() {  # read a KEY=value from .env without sourcing it (values may contain spaces)
  awk -F= -v k="$1" '$0 ~ "^"k"=" {sub("^"k"=",""); print; exit}' .env 2>/dev/null \
    | sed 's/[[:space:]]*#.*$//'
}
MODEL="$(read_env MODEL)"
PROVIDER="$(read_env PROVIDER)"
[ -f .env.sinch ] && { set -a; source .env.sinch; set +a; }

if [ -n "${RELAY_WSS_URL:-}" ]; then
  FWD_URL="$RELAY_WSS_URL"
  URL_LABEL="tunnel ${FWD_URL}"
else
  FWD_URL="ws://127.0.0.1:8765"
  URL_LABEL="local (set RELAY_WSS_URL in .env.sinch to test through your tunnel)"
fi

echo "== Voice Relay health check =="
if lsof -nP -iTCP:8765 -sTCP:LISTEN 2>/dev/null | grep -q python; then
  ok "server listening on 8765"
else
  bad "server NOT listening — start it: ./.venv/bin/python server.py"
fi
if [ "${PROVIDER:-ollama}" = "ollama" ]; then
  if curl -s http://localhost:11434/api/version | grep -q version; then ok "ollama up"; else bad "ollama DOWN — start Ollama, or set PROVIDER=openai-compatible in .env"; fi
  case "$MODEL" in
    *:cloud) ok "model: $MODEL (cloud-routed — validated by the smoke test below)" ;;
    *) if curl -s http://localhost:11434/api/tags | grep -q "$(echo "$MODEL" | cut -d: -f1)"; then ok "model present: $MODEL"; else bad "model '$MODEL' missing from ollama"; fi ;;
  esac
else
  ok "provider: ${PROVIDER} / model: ${MODEL:-unset} (validated by the smoke test below)"
fi
SMOKE_ERR=/tmp/voice-relay-smoke.err
if ./.venv/bin/python ./smoke_test.py "$FWD_URL" 2>"$SMOKE_ERR" | grep -q "SMOKE OK"; then
  ok "end-to-end smoke: $URL_LABEL"
else
  bad "smoke FAILED ($URL_LABEL) — see $SMOKE_ERR"
fi

RELAY_LOG=logs/voice-relay.log
CONSOLE_LOG=logs/voice-relay-console.log
if [ -s "$RELAY_LOG" ] && grep -q '\[caller\]' "$RELAY_LOG" && grep -q '\[emma\]' "$RELAY_LOG"; then
  ok "relay log present with full caller/STT + Emma/TTS markers"
else
  bad "relay log missing full-text [caller]/[emma] markers — make a test call, check logs/ and your LaunchAgent output path"
fi
if [ -s "$CONSOLE_LOG" ]; then
  ok "console bridge log present"
else
  bad "console bridge log missing/empty — check the console LaunchAgent or run ./serve_consoles.py"
fi
if curl -s -o /dev/null -m 3 http://127.0.0.1:8877/; then
  ok "console bridge serving (http://127.0.0.1:8877)"
else
  bad "console DOWN — run ./serve_consoles.py (or start its LaunchAgent)"
fi

echo "== $PASS pass, $FAIL fail =="
if [ "$FAIL" -eq 0 ]; then echo "READY FOR THE CALL"; else echo "FIX THE ✗ ABOVE BEFORE THE DEMO"; fi
