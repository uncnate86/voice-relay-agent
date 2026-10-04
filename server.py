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


async def invoke_llm(history: list[dict], explain_console: bool = False) -> str:
    """Return the full LLM reply as a single string."""
    msgs = _to_lc_messages(history)
    if explain_console:
        # Awareness WITHOUT numbers: the board shows the live KPIs; RELAY refers
        # to them as measurable and points at the screen — never cites values
        # (a spoken number goes stale before TTS finishes it, and the board is
        # the source of truth in the room).
        msgs.append(SystemMessage(content=(
            "The room can see this call's live console: caller turns, your answer "
            "latency, tokens spent, barge-in count — all counting up in real time. "
            "If narrating the dashboard: describe what each row color means and "
            "say these ARE measurable live on the board, but never state specific "
            "numeric values aloud."
        )))
    response = await LLM.ainvoke(msgs)
    _u = getattr(response, "usage_metadata", None) \
        or (getattr(response, "response_metadata", None) or {}).get("token_usage")
    if _u:
        print(f"    [LLM usage] {_u}")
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
                await _send(websocket, json.dumps({"command": "answer"}))
                if GREETING:
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": GREETING,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    print(f"    [emma] {GREETING}")
                    history.append({"role": "assistant", "content": GREETING})

            # ── text/prompt (transcribed speech → LLM → TTS response) ─────────
            elif command in ("text", "prompt"):
                user_text = msg.get("text", "").strip()
                if not user_text:
                    continue
                print(f"    STT → {user_text!r}")
                _t0 = time.perf_counter()
                # console-narration trigger: RELAY explains its own board
                _explain = any(p in user_text.lower() for p in (
                    "dashboard", "what we're looking at", "what are we looking at",
                    "your screen", "the screen", "telemetry", "nervous system"))
                history.append({"role": "user", "content": user_text})

                try:
                    full_reply = await invoke_llm(history, explain_console=_explain)
                    _lat = time.perf_counter() - _t0
                    # full text, single line, parser-friendly (no truncation):
                    # [emma] = the words Sinch will speak (console uses these)
                    print(f"    [emma] {full_reply}")
                    print(f"    [({_lat:.2f}s) LLM turn complete incl. network+model]")
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": full_reply,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    history.append({"role": "assistant", "content": full_reply})

                except Exception as exc:
                    print(f"[!] LLM error: {exc}")
                    _fb = "Sorry, I hit a technical snag. Could you say that again?"
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": _fb,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    print(f"    [emma] {_fb}")

            elif command == "interrupt":
                print(f"    interrupt-detect  reason={msg.get('reason')}")

            # ── dtmf received (keypad → conversation, like any IVR input) ─────
            elif command == "dtmf":
                _seq = msg.get("sequence") or msg.get("digit") or "?"
                print(f"    DTMF received  sequence={_seq!r}")
                _dtmf_t0 = time.perf_counter()
                _user = f"[keypad] pressed {_seq}"
                print(f"    STT → {_user!r}")
                history.append({"role": "user", "content": _user})
                try:
                    full_reply = await invoke_llm(history)
                    _lat = time.perf_counter() - _dtmf_t0
                    print(f"    [emma] {full_reply}")
                    print(f"    [({_lat:.2f}s) LLM turn complete incl. network+model]")
                    await _send(websocket, json.dumps({
                        "command": "text",
                        "text": full_reply,
                        "isLast": True,
                        "isInterruptible": True,
                    }))
                    history.append({"role": "assistant", "content": full_reply})
                except Exception as exc:
                    print(f"[!] LLM error on dtmf: {exc}")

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
