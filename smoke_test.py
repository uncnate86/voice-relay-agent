"""Fake Sinch client: walks the Voice Relay protocol against server.py."""
import asyncio
import json
import sys

import websockets

URI = sys.argv[1] if len(sys.argv) > 1 else "ws://127.0.0.1:8765"


async def main() -> None:
    async with websockets.connect(URI) as ws:
        print(">> connect")
        await ws.send(json.dumps({
            "command": "connect",
            "callId": "smoke-1",
            "serviceId": "smoke-service",
        }))

        # Expect: answer, then greeting text
        for i in range(2):
            reply = await asyncio.wait_for(ws.recv(), timeout=20)
            print("<<", reply)
            msg = json.loads(reply)
            assert msg.get("command") in ("answer", "text"), f"unexpected: {msg}"

        # Caller speaks
        print(">> text (caller turn)")
        await ws.send(json.dumps({
            "command": "text",
            "text": "Hi, what are your hours and do you take weekend calls?",
            "callId": "smoke-1",
        }))

        # Expect: full LLM reply as text
        reply = await asyncio.wait_for(ws.recv(), timeout=120)
        print("<<", reply)
        msg = json.loads(reply)
        assert msg.get("command") == "text" and msg.get("isLast") is True, f"bad reply: {msg}"
        print("\nSMOKE OK — full round-trip works")


asyncio.run(main())