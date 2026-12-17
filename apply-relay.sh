#!/usr/bin/env bash
# Configure your Sinch Voice service so every inbound call reaches the Voice Relay bot.
# Run this from YOUR terminal (it needs your Sinch credentials).
#
#   1) Put credentials in the repo-root .env.sinch (copy .env.sinch.example first):
#        PROJECT_ID, KEY_ID, KEY_SECRET, SERVICE_ID, RELAY_WSS_URL
#      (list-services.sh fills in SERVICE_ID; RELAY_WSS_URL is your wss:// tunnel address)
#   2) ./apply-relay.sh
#
# RELAY_WSS_URL may also come from the environment, or as the first argument:
#        ./apply-relay.sh wss://your-tunnel-address
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env.sinch ]; then set -a; source .env.sinch; set +a; fi
: "${PROJECT_ID:?Set PROJECT_ID in .env.sinch or environment}"
: "${KEY_ID:?Set KEY_ID in .env.sinch or environment}"
: "${KEY_SECRET:?Set KEY_SECRET in .env.sinch or environment}"
: "${SERVICE_ID:?Set SERVICE_ID in .env.sinch or environment (run ./list-services.sh)}"

if [ -n "${1:-}" ]; then
  ENDPOINT="$1"
elif [ -n "${RELAY_WSS_URL:-}" ]; then
  ENDPOINT="$RELAY_WSS_URL"
else
  echo "Set RELAY_WSS_URL in .env.sinch (e.g. wss://your-tunnel-address) or pass it: ./apply-relay.sh wss://..." >&2
  exit 1
fi
case "$ENDPOINT" in
  wss://*) ;;
  *) echo "RELAY_WSS_URL must start with wss:// (got: $ENDPOINT)" >&2; exit 1 ;;
esac
ENDPOINT="${ENDPOINT%/}"   # trailing slash breaks the relay; drop it

echo ">> PATCH callBehavior on service $SERVICE_ID (endpoint: $ENDPOINT)"
curl -sS -X PATCH \
  -u "$KEY_ID:$KEY_SECRET" \
  "https://voice.api.sinch.com/v2/projects/$PROJECT_ID/services/$SERVICE_ID" \
  -H "Content-Type: application/json" \
  -d @- <<JSON | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps(d.get('callBehavior', d), indent=2))" \
       && echo ">> callBehavior updated"
{
  "callBehavior": {
    "type": "STATIC",
    "static": {
      "callName": "caller",
      "commands": [
        { "command": "answer" },
        { "command": "bridgeCall", "bridgeName": "main-bridge" },
        {
          "command": "dial",
          "callName": "voice_relay_call",
          "to": {
            "type": "VOICE_RELAY",
            "voiceRelay": {
              "endpoint":    "$ENDPOINT",
              "ttsVoice":    "Emma",
              "sttLanguage": "en-US"
            }
          },
          "events": {
            "onAnswer": [
              { "command": "bridgeCall", "bridgeName": "main-bridge" }
            ]
          }
        }
      ],
      "events": {
        "onHangup": [
          { "command": "hangup", "callName": "voice_relay_call" }
        ]
      }
    }
  }
}
JSON
