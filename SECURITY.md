# Security policy

This is a learning/demo project, not a hardened production service. Treat the relay
and the live-call console as local development tools.

## Please report privately

If you find a security problem, use GitHub's private vulnerability reporting on this
repository (Security → Report a vulnerability) rather than opening a public issue.
Include what you found, how to reproduce it, and the impact you believe it has.
Please give a reasonable amount of time for a fix before disclosing details.

## What to know before exposing it

- The relay WebSocket (`server.py`, port 8765) has no authentication. Anyone with your
  tunnel URL can open a session and spend your LLM quota. Only run the tunnel while you
  need it, and stop it when you're done.
- The live-call console (`serve_consoles.py`, port 8877) has no authentication. It binds
  to localhost by default; do not expose it to the public internet.
- Keys belong in `.env` and `.env.sinch` (both gitignored). Never commit them or paste
  them into an issue.
- Free-tier model providers may log prompts. Don't send confidential or personal data
  through a free endpoint.
- LLM output is spoken directly to the caller. For anything beyond a demo, add input
  and output guardrails and don't use the bot as an emergency or medical line.
