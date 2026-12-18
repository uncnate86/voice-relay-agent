# Contributing

Thanks for taking a look. Issues and pull requests are welcome.

## Before you open an issue

- Check the [plain-English guide](docs/EASY-GUIDE.md) and [troubleshooting section](docs/EASY-GUIDE.md#if-something-goes-wrong). Most setup problems are one of those steps.
- If you're reporting a bug, include your OS, Python version (`python3 --version`), which provider you're using (NVIDIA NIM, Ollama, OpenAI, ...), and the relevant lines from your terminal or `logs/voice-relay.log`. Remove API keys, access keys, tunnel URLs and phone numbers first.

## Local checks

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.txt
cp .env.example .env        # add a test key or point at Ollama
./.venv/bin/python server.py
# in a second terminal:
./.venv/bin/python smoke_test.py ws://127.0.0.1:8765    # expect: SMOKE OK
bash -n apply-relay.sh list-services.sh check.sh
```

`./check.sh` runs the fuller day-of check if you have a tunnel or log file set up.

## Pull requests

- Keep changes focused and describe what you tested.
- If you change a setup step, update `docs/EASY-GUIDE.md` (and the screenshot or video if the screen changed).
- Never commit `.env`, `.env.sinch`, keys, tokens, webhook URLs, phone numbers or customer data.
- Documentation is written in plain English: short sentences, no unexplained jargon, and commands the reader can copy.

## Security

Please don't report security problems in public issues. See [SECURITY.md](SECURITY.md).
