#!/usr/bin/env python3
"""
Agent Relay WebSocket server — port 8765.
Uses LangChain to support OpenAI, Anthropic Claude, and Google Gemini.

Protocol (from agent-relay.asyncapi.yml):
  1. Sinch sends  {"command": "connect", ...}
  2. Server sends {"command": "answer"}
  3. Sinch sends  {"command": "prompt"/"text", "text": "<transcribed speech>", ...}
  4. Server streams LLM reply back as {"command": "text", "text": "...", "isLast": false|true}
  5. Other inbound commands (interrupt, dtmf, textPlayback*) are logged and ignored.
"""

import asyncio
import json
import os
import time
from dotenv import load_dotenv
import websockets
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

load_dotenv()

# ── Configuration ──────────────────────────────────────────────────────────────
PROVIDER = os.getenv("PROVIDER", "openai").lower()  # openai | claude | gemini
API_KEY  = os.getenv("API_KEY", "")
PORT     = int(os.getenv("PORT", "8765"))

_DEFAULT_MODELS = {
    "openai": "gpt-4o",
    "claude": "claude-haiku-4-5-20251001",
    "gemini": "gemini-2.0-flash",
    "ollama": "minimax-m3:cloud",
}
MODEL       = os.getenv("MODEL",       _DEFAULT_MODELS.get(PROVIDER, "gpt-4o"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
MAX_TOKENS  = int(os.getenv("MAX_TOKENS",    "1024"))
GREETING    = os.getenv("GREETING", "Hello!")

# ── System prompt ──────────────────────────────────────────────────────────────
_system_prompt_path = os.path.join(os.path.dirname(__file__), "system_prompt.md")
if os.path.exists(_system_prompt_path):
    with open(_system_prompt_path) as _f:
        SYSTEM_PROMPT = _f.read().strip()
    print(f"[*] Loaded system prompt ({len(SYSTEM_PROMPT)} chars)")
else:
    SYSTEM_PROMPT = ""

# ── LLM initialisation ─────────────────────────────────────────────────────────
def _build_llm():
    if PROVIDER == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=MODEL,
            api_key=API_KEY,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
    if PROVIDER == "claude":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            model=MODEL,
            api_key=API_KEY,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
    if PROVIDER == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=MODEL,
            google_api_key=API_KEY,
            temperature=TEMPERATURE,
            max_output_tokens=MAX_TOKENS,
        )
    if PROVIDER == "ollama":
        from langchain_ollama import ChatOllama
        kwargs = {
            "model": MODEL,
            "temperature": TEMPERATURE,
            "num_predict": MAX_TOKENS,  # ChatOllama's equivalent of max_tokens
        }
        if os.getenv("OLLAMA_BASE_URL"):
            kwargs["base_url"] = os.getenv("OLLAMA_BASE_URL")  # default localhost:11434
        if "reasoning" in ChatOllama.model_fields:
            # Phone bot: thinking pass OFF by default. Reasoning models burn the
            # token budget in the thinking channel, which yields empty speech
            # (silence on the call) and adds latency. OLLAMA_THINK=1 to enable.
            kwargs["reasoning"] = os.getenv("OLLAMA_THINK", "0") == "1"
        return ChatOllama(**kwargs)
    if PROVIDER == "openai-compatible":
        # Any OpenAI-compatible /chat/completions endpoint: NVIDIA NIM (integrate.api.nvidia.com),
        # Grok (api.x.ai/v1), Together, Fireworks, LM Studio, vLLM…
        from langchain_openai import ChatOpenAI
        base = os.getenv("LLM_BASE_URL", "").rstrip("/")
        if not API_KEY and not base.startswith("http://"):
            raise ValueError("PROVIDER=openai-compatible needs API_KEY (and LLM_BASE_URL unless local).")
        return ChatOpenAI(
            model=MODEL,
            api_key=API_KEY or "not-needed",
            base_url=base or None,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
    raise ValueError(f"Unknown PROVIDER={PROVIDER!r}. Use 'openai', 'claude', 'gemini', 'ollama', or 'openai-compatible'.")

LLM = _build_llm()

# ── LLM streaming ──────────────────────────────────────────────────────────────
def _to_lc_messages(history: list[dict]) -> list:
    msgs = []
    if SYSTEM_PROMPT:
        msgs.append(SystemMessage(content=SYSTEM_PROMPT))
    for entry in history:
        if entry["role"] == "user":
            msgs.append(HumanMessage(content=entry["content"]))
        elif entry["role"] == "assistant":
            msgs.append(AIMessage(content=entry["content"]))
    return msgs


async def invoke_llm(history: list[dict], telemetry: dict | None = None) -> str:
    """Return the full LLM reply as a single string; updates telemetry tokens."""
    msgs = _to_lc_messages(history)
    if telemetry:
        # Self-telemetry: inject this call's live numbers as a fresh final system
        # message so RELAY can narrate its own board on request. Kept out of
        # `history` so nothing pollutes the conversation memory. The numbers are
        # the PREVIOUS-turn state (what the board currently shows).
        msgs.append(SystemMessage(content=(
            "Live telemetry for THIS call (from the console the room is watching). "
            "Facts you may quote if narrating your dashboard: "
            f"caller turns so far: {telemetry.get('turns', 0)}; "
            f"your last answer took {telemetry.get('last_lat', 0):.2f} s; "
            f"your average answer time this call: {telemetry.get('avg_lat', 0):.2f} s; "
            f"tokens spent this call incl. this answer: {telemetry.get('tokens', 0)}; "
            f"barge-ins (caller interrupted your TTS): {telemetry.get('barge_ins', 0)}; "
            f"seconds since call connected: {telemetry.get('uptime_s', 0):.0f}."
        )))
    response = await LLM.ainvoke(msgs)
    _u = getattr(response, "usage_metadata", None) \
        or (getattr(response, "response_metadata", None) or {}).get("token_usage")
    if _u:
        print(f"    [LLM usage] {_u}")
        if telemetry:
            _tot = (_u.get("total_tokens") if isinstance(_u, dict)
                    else getattr(_u, "total_tokens", None))
            if isinstance(_tot, int):
                telemetry["tokens"] += _tot
    return response.content


# ── WebSocket helpers ──────────────────────────────────────────────────────────
def _log_ws(direction: str, raw: str) -> None:
    preview = raw if len(raw) <= 200 else raw[:200] + "…"
    ts = time.strftime("%H:%M:%S") + f".{int(time.time()*1000)%1000:03d}"
    print(f"  [{ts}] WS {direction} {preview}")


async def _send(websocket, payload: str) -> None:
    _log_ws(">>", payload)
    await websocket.send(payload)


# ── Connection handler ─────────────────────────────────────────────────────────
async def handle_connection(websocket):
    """Handle a single Agent Relay WebSocket session."""
    history: list[dict] = []
    session_info: dict = {}

    print(f"[+] Connected: {websocket.remote_address}")

    try:
        async for raw in websocket:
            _log_ws("<<", raw)
            if "telemetry" not in dir():
                telemetry: dict = {}
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                print(f"[!] Invalid JSON: {raw!r}")
                continue

            command = msg.get("command")

            # ── connect ───────────────────────────────────────────────────────
            if command == "connect":
                session_info = msg
                print(f"    connect  callId={msg.get('callId')}  serviceId={msg.get('serviceId')}")
                telemetry = {"turns": 0, "tokens": 0, "barge_ins": 0,
                             "last_lat": 0.0, "lat_sum": 0.0, "lat_n": 0,
                             "started": time.perf_counter()}
                await _send(websocket, json.dumps({"command": "answer"}))
                if GREETING:
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": GREETING,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    history.append({"role": "assistant", "content": GREETING})

            # ── text/prompt (transcribed speech → LLM → TTS response) ─────────
            elif command in ("text", "prompt"):
                user_text = msg.get("text", "").strip()
                if not user_text:
                    continue
                print(f"    STT → {user_text!r}")
                _t0 = time.perf_counter()
                if "telemetry" not in locals():
                    telemetry = {"turns": 0, "tokens": 0, "barge_ins": 0,
                                 "last_lat": 0.0, "lat_sum": 0.0, "lat_n": 0,
                                 "started": time.perf_counter()}
                history.append({"role": "user", "content": user_text})

                try:
                    full_reply = await invoke_llm(history,
                        telemetry={
                            "turns": telemetry["turns"],
                            "last_lat": telemetry["last_lat"],
                            "avg_lat": (telemetry["lat_sum"] / telemetry["lat_n"]) if telemetry["lat_n"] else 0.0,
                            "tokens": telemetry["tokens"],
                            "barge_ins": telemetry["barge_ins"],
                            "uptime_s": time.perf_counter() - telemetry["started"],
                        })
                    _lat = time.perf_counter() - _t0
                    telemetry["turns"] += 1
                    telemetry["last_lat"] = _lat
                    telemetry["lat_sum"] += _lat
                    telemetry["lat_n"] += 1
                    print(f"    [({_lat:.2f}s) LLM turn complete incl. network+model] LLM ← {full_reply[:80]!r}{'…' if len(full_reply) > 80 else ''}")
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": full_reply,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    history.append({"role": "assistant", "content": full_reply})

                except Exception as exc:
                    print(f"[!] LLM error: {exc}")
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": "Sorry, I hit a technical snag. Could you say that again?",
                        "isLast": True,
                        "isInterruptible": True,
                    }))

            elif command == "interrupt":
                print(f"    interrupt-detect  reason={msg.get('reason')}")
                telemetry["barge_ins"] += 1

            # ── dtmf received ─────────────────────────────────────────────────
            elif command == "dtmf":
                print(f"    DTMF received  sequence={msg.get('sequence')!r}")

            # ── playback events ───────────────────────────────────────────────
            elif command in ("textPlaybackStart", "textPlaybackStop", "textPlaybackCancel"):
                print(f"    playback  event={command}  batch={msg.get('batchSequence')}")

            else:
                print(f"    unknown command: {command!r}")

    except websockets.exceptions.ConnectionClosed as exc:
        print(f"[-] Connection closed ({exc.code}): {exc.reason}")
    except Exception as exc:
        print(f"[!] Unexpected error: {exc}")
    finally:
        print(f"[-] Session ended  callId={session_info.get('callId', 'unknown')}")


async def main():
    print(f"[*] Provider: {PROVIDER}  Model: {MODEL}  Temp: {TEMPERATURE}  MaxTokens: {MAX_TOKENS}")
    print(f"[*] Agent Relay listening on ws://0.0.0.0:{PORT}")
    async with websockets.serve(handle_connection, "0.0.0.0", PORT):
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    asyncio.run(main())
