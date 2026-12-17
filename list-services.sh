#!/usr/bin/env bash
# Lists your Sinch voice services, asks which one to use for the relay,
# and writes SERVICE_ID into .env.sinch. No editor needed.
#   ./list-services.sh
set -euo pipefail
cd "$(dirname "$0")"               # script sits at repo root; credentials in .env.sinch
ENV_FILE=.env.sinch
[ -f "$ENV_FILE" ] && { set -a; source "$ENV_FILE"; set +a; }
: "${PROJECT_ID:?Set PROJECT_ID in .env.sinch first}"
: "${KEY_ID:?Set KEY_ID in .env.sinch first}"
: "${KEY_SECRET:?Set KEY_SECRET in .env.sinch first}"

RESP="$(mktemp)"
curl -sS -u "$KEY_ID:$KEY_SECRET" \
  "https://voice.api.sinch.com/v2/projects/$PROJECT_ID/services" -o "$RESP"

python3 - "$ENV_FILE" "$RESP" <<'PY'
import json, os, re, sys

env_path, resp_path = sys.argv[1], sys.argv[2]
raw = open(resp_path).read()
try:
    data = json.loads(raw)
except json.JSONDecodeError:
    sys.exit(f"Unexpected API response: {raw[:300]}")

svcs = data.get("services") or data.get("service") or []
if isinstance(svcs, dict):
    svcs = [svcs]
if not svcs:
    sys.exit(f"No services found in response: {raw[:300]}")

def sid(s):  return s.get("serviceId") or s.get("id") or "?"
def name(s): return s.get("displayName") or s.get("name") or s.get("description") or ""

print("\nYour Sinch voice services:")
for i, s in enumerate(svcs, 1):
    print(f"  [{i}] {sid(s)}  {name(s)}")

sys.stdout.flush()
try:
    with open("/dev/tty", "w") as prompt, open("/dev/tty") as tty:
        print("\nWhich service answers your calls for the bot? [1]: ", end="", file=prompt, flush=True)
        choice = tty.readline().strip() or "1"
except OSError:
    choice = os.getenv("SERVICE_CHOICE", "").strip() or "1"
svc = svcs[int(choice) - 1]
service_id = sid(svc)

env_txt = open(env_path).read()
line = f"SERVICE_ID={service_id}"
if re.search(r"^SERVICE_ID=.*$", env_txt, flags=re.M):
    env_txt = re.sub(r"^SERVICE_ID=.*$", line, env_txt, count=1, flags=re.M)
else:
    env_txt = env_txt.rstrip("\n") + "\n" + line + "\n"
open(env_path, "w").write(env_txt)
print(f"\nSERVICE_ID written to {env_path}: {service_id}")
print("Now run:  ./apply-relay.sh")
PY
