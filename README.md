# voice-relay-agent

**A real phone number that answers with an AI — without writing any audio code.**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)

[![Watch the 94-second walkthrough](docs/screenshots/00-walkthrough-cover.png)](docs/guide-video.mp4)

**New here? Start with the plain-English guide → [`docs/EASY-GUIDE.md`](docs/EASY-GUIDE.md).**
It walks a non-engineer from a free Sinch account to their first live phone call using only free tiers — 20 screenshots, a 94-second walkthrough video, and a copy-paste command at every step. No credit card needed to try.

Sinch's **Voice Relay** does speech-to-text and text-to-speech at the platform edge. This small Python server sends plain text to an LLM and back to the call.

Built from Sinch's [`voice-relay` tutorial](https://developers.sinch.com/docs/voice-2.0/tutorials/voice-relay)
(repo: [`sinch/sinch-voice-tutorials`](https://github.com/sinch/sinch-voice-tutorials),
Apache-2.0), with local fixes and extensions. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the protocol, ops notes, and the
lessons from taking it to a live call.

**Links:** [Setup guide](docs/EASY-GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Walkthrough video](docs/guide-video.mp4) · [Screenshots](docs/screenshots/)

## What you need (all free to try)

| Piece | Free option | Notes |
|---|---|---|
| Phone number + speech | [Sinch Build Dashboard](https://dashboard.sinch.com/signup) | Free trial: test credits and a free voice test number that receives calls for your first 2 weeks ([trial limits](https://support.sinch.com/hc/en-us/articles/58114067584019-What-are-the-limits-of-a-Voice-API-v2-trial-account-and-how-do-I-upgrade)). Trial calls are one at a time and capped at a few minutes. After the trial, add billing and rent a number. |
| The AI | [NVIDIA NIM](https://build.nvidia.com) free API key | Free for prototyping, rate-limited (up to ~40 requests/minute for most models) and prompts are logged — don't send confidential data. Or run [Ollama](https://ollama.com) locally for free. OpenAI, Claude and Gemini keys also work. |
| Public tunnel | [ngrok](https://ngrok.com) free tier | The free address rotates each time you restart ngrok. cloudflared and Tailscale Funnel also work. |
| Python | [python.org](https://www.python.org/downloads/) | Python 3.10 or newer. Check with `python3 --version` — macOS's built-in Python is 3.9, so install the current one from python.org if it reports 3.9. |

## How it works

```mermaid
graph TD
    P["Phone caller (PSTN)"] -->|"dials your Sinch number"| S["Sinch Voice platform<br>answer - listen (STT) - speak (TTS)"]
    S -->|"caller's words as TEXT<br>wss:// (secure WebSocket)"| T["Tunnel<br>ngrok / cloudflared / Tailscale Funnel"]
    T -->|"same text, delivered"| W["relay server (server.py :8765)<br>your computer - zero audio code"]
    W -->|"question: plain text"| L["LLM endpoint<br>NVIDIA NIM (free) / Ollama / other"]
    L -->|"answer: plain text"| W
    W -->|"reply text"| T
    T -->|"reply text"| S
    S -->|"TTS reads it aloud"| P
    style S fill:#fff6d1
    style W fill:#aecfff
    style L fill:#05968820
```

- **Voice Relay protocol** (text messages over one WebSocket): `connect` / `answer` /
  `text`+`isLast` / `interrupt` / `dtmf` / `textPlayback*`. Not part of Sinch's REST
  contract — treat it as the example's contract.
- **Inbound routing:** the number points at a Voice API v2 *service* (Numbers → your
  number → **Voice** tab → **App ID** → **Edit** → "My first service (Programmable
  Voice)"). That service's **Configure call behaviour** → **Predefined call
  behaviour** STATIC SVAML points a `VOICE_RELAY` destination at your `wss://`
  endpoint; `apply-relay.sh` PATCHes the same script onto the service.

## Quick start (technical)

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
cp .env.example .env                    # set API_KEY + MODEL (see below)
./.venv/bin/python server.py            # prints: Agent Relay listening on ws://0.0.0.0:8765
```

In a second terminal, verify the server and LLM work with a fake Sinch client — no
tunnel, no phone number needed:

```bash
./.venv/bin/python smoke_test.py ws://127.0.0.1:8765    # expect: SMOKE OK
```

Then expose the server and point Sinch at it:

```bash
ngrok http 8765                         # → wss://<random>.ngrok-free.app (or: tailscale funnel --bg 8765)
# Mac, if you dragged ngrok into your home folder: ~/ngrok http 8765
```

Paste the SVAML from `docs/ARCHITECTURE.md` into the service's call behaviour in the
dashboard (Voice & Video → Programmable Voice (BETA) → Services → My first service →
**Configure call behaviour** → SVAML script), or run `./apply-relay.sh` (below),
replacing the endpoint with your `wss://` address. Sinch can take up to ~10 minutes to
propagate a change. Then call your number.

### Choosing an LLM

`.env.example` defaults to `PROVIDER=openai-compatible` with NVIDIA NIM:

```bash
PROVIDER=openai-compatible
LLM_BASE_URL=https://integrate.api.nvidia.com/v1
API_KEY=nvapi-...                       # free key from https://build.nvidia.com
MODEL=nvidia/nemotron-3.5-bolt-e4b   # use a model with a Free Endpoint; copy its ID exactly
```

Any OpenAI-compatible endpoint works (NVIDIA NIM, Grok `https://api.x.ai/v1`, Together,
vLLM, LM Studio, ...). To use a local model instead:

```bash
PROVIDER=ollama
MODEL=llama3.1:8b                       # any model you have pulled; OLLAMA_THINK=1 enables reasoning (see below)
```

`openai`, `claude` and `gemini` providers are also built in — set `PROVIDER`, `API_KEY`
and optionally `MODEL`; install the matching extra package from the comments in
`requirements.txt`.

> Phone conversations live or die on latency. Many free NVIDIA models are reasoning
> models: they can think before answering, which makes the bot slow (or, if the token
> budget runs out, silent). The example model is a reasoning-capable one — if replies
> feel slow, try another Free Endpoint model. With Ollama, reasoning is off by default.

## Point Sinch at your server: two ways

**A. Dashboard (no API keys needed).** In the [Sinch Build Dashboard](https://dashboard.sinch.com):
Voice & Video → Programmable Voice (BETA) → Services → **My first service** →
**Configure call behaviour** → **Predefined call behaviour**, and paste the STATIC
SVAML from `docs/ARCHITECTURE.md` with your `wss://` endpoint into **SVAML script
(JSON)**. Click **Save configuration** and allow ~10 minutes to propagate. (First
point the number at the service: Numbers → your number → **Voice** tab → **App ID** →
**Edit** → "My first service (Programmable Voice)" → **Save**.)

**B. Scripts (needs your access key).** Create an access key at
[dashboard.sinch.com/settings/access-keys](https://dashboard.sinch.com/settings/access-keys)
— your Project ID is shown on the same page (or under Voice → Getting Started → Auth
details).
Put them in `.env.sinch` (gitignored):

```bash
cp .env.sinch.example .env.sinch        # fill PROJECT_ID, KEY_ID, KEY_SECRET, SINCH_NUMBER, RELAY_WSS_URL
./list-services.sh                      # lists your voice services → writes SERVICE_ID into .env.sinch
./apply-relay.sh                        # PATCHes the STATIC Voice Relay SVAML onto that service
```

Basic auth (`KEY_ID:KEY_SECRET`) is rate-limited and meant for testing; use OAuth for
production. For an outbound call, `POST /v2/projects/{id}/calls` naming the service
works regardless of number binding.

### Health check

`./check.sh` runs day-of gates: server on :8765, Ollama (if used), an end-to-end smoke
test (local by default, or through your tunnel when `RELAY_WSS_URL` is set in `.env.sinch`),
the full-text log markers, and the console bridge.

## Live-call console (optional)

```bash
./.venv/bin/python serve_consoles.py    # tails the transcript, serves an SSE dashboard on 127.0.0.1:8877
```

Open <http://127.0.0.1:8877>. Color-coded live timeline: caller's words (STT, honey),
model reply (LLM, ocean — with per-turn latency + token badges), spoken lines (TTS,
violet), barge-ins (red), plus status pill. It is cosmetic — the phone demo works
without it. It binds to localhost only; set `CONSOLE_HOST=0.0.0.0` to share it on your
LAN, and don't expose it to the internet (it has no authentication).

## Always-on (macOS)

```bash
cp launchd/com.example.voice-relay.plist.example ~/Library/LaunchAgents/com.example.voice-relay.plist
cp launchd/com.example.voice-relay-console.plist.example ~/Library/LaunchAgents/com.example.voice-relay-console.plist
# edit /Users/YOUR-USERNAME paths inside both files, then:
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.voice-relay.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.voice-relay-console.plist
tail -f logs/voice-relay.log            # live transcript
```

Launchd covers crashes, not sleep — keep the machine awake for demo days.

## Files

| File | Purpose |
|---|---|
| `server.py` | Relay WebSocket server (LangChain; ollama / openai-compatible / openai / claude / gemini) |
| `system_prompt.md` | Agent persona — loaded once at startup |
| `.env.example` | Agent config: `PROVIDER`, `MODEL`, `API_KEY`, `GREETING`, ... |
| `.env.sinch.example` | Sinch credentials for the helper scripts: `PROJECT_ID`, `KEY_ID`, `KEY_SECRET`, `SERVICE_ID`, `RELAY_WSS_URL` |
| `smoke_test.py` | Fake-Sinch client: connect → answer → greeting → one turn |
| `serve_consoles.py` + `console.html` | Live-call console bridge (SSE dashboard) |
| `apply-relay.sh` / `list-services.sh` / `check.sh` | Sinch configuration + day-of health check |
| `docs/EASY-GUIDE.md` | **Non-technical walkthrough** — free account, keys, tunnel, first call |
| `docs/ARCHITECTURE.md` | Engineering notes: architecture, wire protocol, ops, failure log |
| `docs/guide-video.mp4` | 94-second video walkthrough of the guide (Qwen3-TTS narration) |
| `docs/screenshots/` | 20 screenshots used in the plain-English guide |
| `launchd/*.plist.example` | Auto-start LaunchAgent templates (logs in repo `logs/`) |
| `voice-relay-explainer.mp4` + `video_assets/` | 80-second architecture explainer (optional) |

## Local changes vs upstream tutorial

1. `PROVIDER=ollama` branch (`langchain-ollama`; `num_predict` instead of `max_tokens`).
2. Reasoning-model guard: `reasoning` off by default — thinking models burn the token
   budget and can return **empty speech** (silence on the call). `OLLAMA_THINK=1` to enable.
3. Per-turn fallback message on LLM errors (upstream left the caller in dead air).
4. `PROVIDER=openai-compatible` for any OpenAI-style endpoint (NVIDIA NIM, Grok, vLLM, ...).
5. Live-call console (`serve_consoles.py` + `console.html`) with full-text STT/TTS rows,
   per-turn latency and token usage.
6. Day-of health check (`check.sh`) and Sinch-side helper scripts.
7. Plain-English setup guide (`docs/EASY-GUIDE.md`), 20 screenshots, and a video walkthrough.

## Notes, limits & privacy

- One process, one connection per call; conversation history is in memory and is lost on hangup.
- No authentication on the WebSocket relay or the console. Anyone who knows your tunnel
  URL can open a session and use your LLM quota — keep the tunnel running only while you
  need it, and don't commit your tunnel URL or keys.
- Your keys live in `.env` / `.env.sinch` (both gitignored). Never commit them.
- Free-tier NVIDIA prompts are logged and rate-limited, and the trial terms are for
  prototyping — don't route sensitive or production traffic through the free tier.
- Model output goes straight to TTS. For real callers, add guardrails and keep the
  persona scoped; don't use this as an emergency or medical line.

## Contributing

Bug reports, fixes and docs improvements are welcome — open an issue or a pull request.
See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run the local checks, and
[SECURITY.md](SECURITY.md) for reporting security issues.

## License

Apache-2.0, matching the upstream tutorial this is derived from. Sinch and Voice Relay
are trademarks of Sinch; this repository is an independent example, not an official
Sinch product.
