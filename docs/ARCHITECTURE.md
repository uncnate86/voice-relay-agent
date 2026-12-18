---
updated: 2026-10-02
type: reference
tags: [infrastructure, sinch, voice, llm, telephony, tunnel, websocket]
---

# Voice Relay Agent — architecture & field notes

**Thesis:** a real phone number answers with an LLM agent — STT/TTS handled entirely by
Sinch, intelligence by a small Python server, no audio code anywhere. Built from
Sinch's `voice-relay` tutorial (Apache-2.0); the mechanisms below were verified live on
a real call (inbound, outbound, barge-in, fallback).

---

## Architecture

```mermaid
graph TD
    P[Caller's phone PSTN] -->|inbound to your Sinch number| S[Sinch Voice platform]
    S -->|"STT transcript as JSON text"| W["server.py :8765<br>WebSocket · text-in/text-out"]
    W -->|"LLM reply as text"| S
    S -->|"TTS speaks it"| P
    W -->|LangChain| L["LLM<br>NVIDIA NIM / Ollama / OpenAI-compatible"]
    T["Public tunnel<br>ngrok / cloudflared / Tailscale Funnel<br>wss://YOUR-TUNNEL-ADDRESS"] -.public wss:// entry.-> W
    S -->|"wss:// (TLS)"| T

    style W fill:#e8f0fe
    style L fill:#e8f0fe
```

The point of Voice Relay: **Sinch owns audio**. Your server speaks a small message
protocol over one WebSocket; swap the LLM without touching anything else. Contrast
with **Streams** (sibling product): raw bidirectional PCM to your server when you need
full speech-pipeline control.

| Leg | Owner | Detail |
|---|---|---|
| Phone + audio | Sinch | STT (`en-US`), TTS voice (`Emma` by default), barge-in enabled |
| Public tunnel | You | stable URL, TLS included; `wss://` form is what Sinch dials |
| Relay server | You | Python `websockets`, port 8765, per-call in-memory history |
| Intelligence | You | any LangChain chat model: `ollama`, `openai-compatible`, `openai`, `claude`, `gemini` |

---

## Repository layout

```text
voice-relay-agent/
├── server.py                   # relay server: provider branches + LLM-error fallback
├── system_prompt.md            # persona (loaded once at startup)
├── .env.example                # agent config (provider, model, key, greeting)
├── .env.sinch.example          # Sinch credentials for the helper scripts
├── apply-relay.sh              # PATCHes STATIC callBehavior (creds from .env.sinch)
├── list-services.sh            # lists services → writes SERVICE_ID into .env.sinch
├── check.sh + smoke_test.py    # day-of health check + fake-Sinch client
├── serve_consoles.py + console.html   # live-call console (SSE dashboard)
├── docs/EASY-GUIDE.md          # non-technical walkthrough
├── docs/ARCHITECTURE.md        # this document
├── docs/guide-video.mp4        # 94-second walkthrough video (Qwen3-TTS narration)
├── docs/screenshots/           # 20 screenshots used in the walkthrough
├── launchd/*.plist.example     # auto-start LaunchAgent templates (macOS)
├── logs/                       # runtime logs (gitignored)
└── video_assets/, voice-relay-explainer.mp4   # architecture explainer video
```

Two `.env` files, two jobs: **`.env`** = agent config (provider, model, key, greeting;
read by `server.py`); **`.env.sinch`** = Sinch credentials (`PROJECT_ID`, `KEY_ID`,
`KEY_SECRET`, `SERVICE_ID`, `RELAY_WSS_URL`) — read by the shell scripts only, never by
`server.py`.

---

## The wire protocol (Sinch ⇄ server)

Text messages, one JSON object per frame. **Caveat: this protocol is the example's
assumption, not the REST contract** — if Sinch changes field names, the symptom is a
silent or one-sided call.

| Direction | `command` | Meaning |
|---|---|---|
| Sinch → server | `connect` | session start; carries `callId`, `serviceId`, `callHeaders` |
| server → Sinch | `answer` | accept the relay |
| server → Sinch | `text` + `isLast:true` | words for TTS to speak |
| Sinch → server | `text` / `prompt` | caller's transcribed speech |
| Sinch → server | `interrupt` | caller spoke during playback (barge-in) |
| Sinch → server | `dtmf`, `textPlaybackStart/Stop/Cancel` | keypad, playback lifecycle |

Observed on a live call: STT can also send `isCorrection:true` with accumulated text when
the caller rephrases mid-turn — the server feeds the whole corrected string to the LLM,
which is why turn-by-turn context stays honest.

### Server hot spots (in `server.py`)

```python
# ── the turn: transcript in, greeting/reply out ──────────────────────────────
elif command in ("text", "prompt"):
    user_text = msg.get("text", "").strip()
    history.append({"role": "user", "content": user_text})
    full_reply = await invoke_llm(history)          # LangChain ainvoke, full history
    await _send(websocket, json.dumps({
        "command": "text",
        "text": full_reply,
        "isLast": True,             # single-shot reply; stream with isLast:false chunks to cut latency
        "isInterruptible": True,    # Sinch may cut playback for barge-in
    }))
    history.append({"role": "assistant", "content": full_reply})
```

Local additions vs upstream (upstream errors left callers in silence; both verified):

```python
# ollama provider branch — ChatOllama uses num_predict, not max_tokens
if PROVIDER == "ollama":
    from langchain_ollama import ChatOllama
    kwargs = {"model": MODEL, "temperature": TEMPERATURE, "num_predict": MAX_TOKENS}
    if "reasoning" in ChatOllama.model_fields:
        kwargs["reasoning"] = os.getenv("OLLAMA_THINK", "0") == "1"  # OFF → avoids empty-speech bug

# per-turn fallback so an LLM failure hears an apology, not dead air
except Exception as exc:
    await _send(websocket, json.dumps({
        "command": "text",
        "text": "Sorry, I hit a technical snag. Could you say that again?",
        "isLast": True, "isInterruptible": True,
    }))
```

---

## Phone-side configuration

The call behavior for the bot is a STATIC SVAML script: every inbound call answers,
bridges, and dials the relay leg.

```json
{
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
          "endpoint": "wss://YOUR-TUNNEL-ADDRESS",
          "ttsVoice": "Emma",
          "sttLanguage": "en-US"
        }
      },
      "events": { "onAnswer": [ { "command": "bridgeCall", "bridgeName": "main-bridge" } ] }
    }
  ],
  "events": {
    "onHangup": [ { "command": "hangup", "callName": "voice_relay_call" } ]
  }
}
```

`voiceRelay` required fields: `endpoint` (`wss://`, no trailing slash), `ttsVoice`,
`sttLanguage` (BCP-47). Optional: `enableInterruptions` (default true), `callHeaders[]`
(≤16 pairs — the clean way to pass tenant/campaign IDs into `connect`).

**Two ways to apply it:**

1. **Dashboard, on the service:** Voice & Video → Programmable Voice (BETA) →
   Services → your service → **Configure call behaviour** → **Predefined call
   behaviour** → **SVAML script (JSON)**, paste the SVAML → **Save configuration**.
   The number must point at the same service (Numbers → your number → **Voice** tab →
   **App ID** → **Edit** → "My first service (Programmable Voice)" → **Save**).
2. **API, on the service:** `./apply-relay.sh` PATCHes
   `PATCH /v2/projects/{PROJECT_ID}/services/{SERVICE_ID}` with `callBehavior.type = STATIC`
   and the same script, using `RELAY_WSS_URL` from `.env.sinch`.

Binding notes learned the hard way:

- A v2 voice *service* assignment through the Numbers API is rejected
  (`400 "Invalid type in voice configuration: RTC"`) — numbers accept only an `appId`
  in that field; a service is selected through the dashboard / service configuration.
- A number pointed at a legacy RTC app with no webhook answers with an error beep and
  hangs up instantly, and the relay server logs nothing. Symptom chain: zero relay log
  entries + number lookup showing `type: RTC`.
- Outbound calls sidestep number binding: `POST /v2/projects/{id}/calls` names the
  service in the request (replace the `to` with `VOICE_RELAY` and the `messages` block
  with a `dial` + bridge script).

---

## Operations

```bash
# 1. server — launchd (com.example.voice-relay) or foreground:
./.venv/bin/python server.py
launchctl kickstart -k gui/$(id -u)/com.example.voice-relay   # if installed as a LaunchAgent
tail -f logs/voice-relay.log                                  # watch a live call
tail -f logs/voice-relay-console.log                          # console-bridge diagnostics

# 2. tunnel (pick one)
ngrok http 8765                    # free; address rotates each restart
cloudflared tunnel --url http://localhost:8765
tailscale funnel --bg 8765         # arg order matters; `tailscale funnel 8765 --bg` fails

# 3. one-shot health check (server, model, smoke test, logs, console bridge)
./check.sh                         # expect: 0 fail — READY FOR THE CALL

# 4. apply / verify the Sinch side (needs .env.sinch)
./apply-relay.sh
```

### Live-call console

`./serve_consoles.py` tails `logs/voice-relay.log` and serves an SSE dashboard on
`127.0.0.1:8877` (`CONSOLE_PORT`, `CONSOLE_HOST` to override; no auth — keep it local).
Rows: STT (honey), LLM (ocean, latency + token badges), TTS (violet), barge-ins (red),
plumbing (grey). Status pill goes 🟢 Live the moment the bridge answers; without a
bridge it shows the serve command.

- `server.py` writes the caller transcript as one JSON-escaped `[caller]` marker and the
  full spoken reply as one JSON-escaped `[emma]` marker, so quotes, newlines and Unicode
  survive log parsing. The bridge does not parse preview-truncated raw `WS >>` frames.
- Self-healing tail: if the log file disappears (cleanup, rotation) the bridge waits for
  it to reappear instead of dying silently.

| Check | Expected |
|---|---|
| `lsof -nP -iTCP:8765 -sTCP:LISTEN` | python3 (server.py) |
| smoke client | `answer` → greeting `text` → reply |
| call the number | greeting in ~2s; barge-in interrupts fire on overlap |

Known limits, stated plainly: single process, one connection per call; history is
in-memory per call (gone on hangup); laptop sleep kills both server and tunnel (launchd
covers crashes, not sleep).

---

## What failed, in order (don't repeat these)

1. **Reasoning models + token budget = silent caller.** A reasoning model through
   `ChatOllama` could intermittently return `content: ""` — the thinking pass burns
   `num_predict` and nothing is left to speak. Symptom: log shows an empty reply while
   the model is clearly working. Fix: `reasoning: False` by default (`OLLAMA_THINK=1` to
   re-enable), or pick a non-reasoning model.
2. **Some models are disqualified for speech** even with reasoning off: their `content`
   is planning prose ("The user is asking about… I should…"), which TTS reads aloud.
   Test a candidate with the smoke test and listen for natural, in-persona answers.
3. **Numbers API PATCH** with `voiceConfiguration.serviceId` → 400 "Invalid type in
   voice configuration: RTC" — the Numbers API only accepts an `appId` there. The
   working route is the dashboard: Numbers → your number → **Voice** tab → **App ID** →
   **Edit** → pick "My first service (Programmable Voice)" → **Save**. Afterwards the
   Numbers API shows `voiceConfiguration.appId` equal to the v2 `serviceId`.
4. **A legacy RTC app binding** ("Test Application (Voice & Video)") caused an instant
   error beep and hangup with no relay log entries. Fix: point the number at the v2
   service as in 3, and set that service's STATIC SVAML (the call behaviour lives on
   the service, not the number).
5. **Tunnel CLI argument order** (Tailscale): `tailscale funnel 8765 --bg` → "invalid
   argument format". Correct: `tailscale funnel --bg 8765`.
6. **Docs MCP rate-limits** after ~10 rapid calls ("Service Unavailable" page); space
   the calls or fall back to the dashboard.
7. **Console stayed green but showed no rows** when the log file was deleted: launchd
   kept writing to an unlinked file descriptor while the console tailed the missing
   path. Fixed by keeping logs in the checkout's `logs/` directory, making
   `serve_consoles.py` self-healing, and adding log-existence + `[emma]` marker gates
   to `check.sh`.

---

## Security notes

- The relay WebSocket and the console have **no authentication**. The tunnel URL is
  public while the tunnel runs; anyone with it can open a session and spend your LLM
  quota, or watch transcripts in the console. Keep the tunnel off when idle and don't
  share the URL.
- `.env` (LLM key) and `.env.sinch` (Sinch access key) are gitignored. The access key
  secret is shown only once at creation; rotate it if lost.
- Basic auth (`KEY_ID:KEY_SECRET`) is intended for testing and is heavily rate-limited;
  production should use OAuth access tokens.
- Free NVIDIA NIM prompts are logged; free-tier terms cover prototyping only.
- LLM output goes straight to TTS. Add moderation/guardrails before using with the
  public, and never route emergencies.

Related topics to explore next: Sinch Voice Relay API reference
(<https://developers.sinch.com/docs/voice-2.0/api-reference/x-voice-relay>) and the
Sinch tutorial this repo derives from
(<https://developers.sinch.com/docs/voice-2.0/tutorials/voice-relay>).
