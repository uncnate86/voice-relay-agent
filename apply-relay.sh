#!/usr/bin/env bash
# Configure your Sinch Voice service so every inbound call reaches the Voice Relay bot.
# Run this from YOUR terminal (it needs your Sinch credentials).
#
#   1) Put credentials in the repo-root .env (copy .env.example if you haven't):
#        PROJECT_ID, KEY_ID, KEY_SECRET, SERVICE_ID
#      (cp .env.sinch.example .env.sinch first)
#   2) ./apply-relay.sh   (from this 4.1-voice-relay folder)
#
# Endpoint is your Tailscale Funnel URL — stable, no re-config on restarts.
set -euo pipefail
cd "$(dirname "$0")/.."

ENDPOINT="wss://YOUR-TUNNEL-ADDRESS"

if [ -f .env.sinch ]; then set -a; source .env.sinch; set +a; fi
: "${PROJECT_ID:?Set PROJECT_ID in .env or environment}"
: "${KEY_ID:?Set KEY_ID in .env or environment}"
: "${KEY_SECRET:?Set KEY_SECRET in .env or environment}"
: "${SERVICE_ID:?Set SERVICE_ID in .env or environment}"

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