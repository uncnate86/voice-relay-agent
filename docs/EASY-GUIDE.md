# Build your own AI phone line — the plain-English guide

**What you'll end up with:** a real phone number that, when anyone calls it, is
answered by an AI that listens, thinks, and talks back. You'll set it up yourself
by copying and pasting the commands in this guide. No programming experience needed.

**Prefer to watch?** [Video walkthrough](guide-video.mp4) — about 1 minute 35 seconds, with voice-over — then follow the steps below.


**What it costs: $0 to try.**

| Piece | What it does | Free option |
|---|---|---|
| **Sinch** | Gives you the phone number; turns the caller's speech into text and your AI's text back into speech | Every new account gets free trial credits and a **free test number** that can receive calls for your first two weeks |
| **NVIDIA** | The "brain" that writes the answers | Free API key at [build.nvidia.com](https://build.nvidia.com) for prototyping (rate-limited) |
| **ngrok** | A secure "door" from the internet to your computer | Free tier |
| **Python** | Runs the small server program on your computer | Free from [python.org](https://www.python.org/downloads/) |

**What you need:** a computer running **Mac or Windows** (the copy-paste commands
below are written for those), a phone to call yourself from, and about 45 minutes.
No credit card is needed for the trial. Linux users can follow along by adapting the
commands (see the README).

> **The honest fine print:** the Sinch trial is for learning — your test number
> receives calls for two weeks, one call at a time, with calls capped at a few
> minutes ([Sinch's trial limits](https://support.sinch.com/hc/en-us/articles/58114067584019-What-are-the-limits-of-a-Voice-API-v2-trial-account-and-how-do-I-upgrade)). After that, you add a payment method to Sinch to keep a real number
> running (a few dollars a month plus pennies per minute). The NVIDIA free tier is
> for prototyping: it's rate-limited and it logs the prompts and answers, so don't
> send secrets or private data. Everything below works within those limits.

---

## The big picture

```mermaid
graph TD
    A["Someone dials<br>your Sinch number"] --> B["SINCH<br>the phone company for software<br>answers - listens - speaks"]
    B -->|"turns speech into text<br>through a secure pipe"| C["TUNNEL (ngrok)<br>a door to your computer from the internet"]
    C --> D["YOUR COMPUTER<br>one small program that moves text"]
    D -->|"sends the caller's words"| E["NVIDIA AI BRAIN<br>free with your account"]
    E -->|"writes the reply"| D
    D -->|"sends the reply text back"| C
    C -->|"text goes back to Sinch"| B
    B -->|"Emma reads the reply aloud<br>to your caller"| A
    style B fill:#fff6d1
    style E fill:#d1f0e8
```

You never touch audio. The clever part — listening and talking — is done for you by
Sinch. Your computer only shuffles text between Sinch and the AI.

**You'll create three free accounts, in this order: Sinch → NVIDIA → ngrok.**

---

# Part 1 — Sinch: your phone number (and your keys)

## 1. Create your account

1. Go to <https://dashboard.sinch.com/signup> and type your **email address** — click
   **Continue**.
2. Choose how you'll sign in: **Create a passkey** (Face ID / Touch ID / Windows
   Hello — fastest), or click **Continue with password** and pick a password. The
   password needs at least **12 characters** and the strength meter has to say
   **excellent**. Either way, follow the prompt.

   ![Sinch sign-up email screen](screenshots/01-signup-email.png)
   ![Create a passkey or continue with password](screenshots/02-signup-passkey.png)
   ![Choose a password](screenshots/03-signup-password.png)
3. Sinch emails you a **6-digit code** — type it in.
4. Enter your **mobile number**, then the **code Sinch texts you**. Your number is
   now "verified" — handy, because the trial lets you call **verified numbers** only,
   and that includes test calls.
5. Enter your **first name, last name and country**, then finish. The country sets
   your billing currency and your test number and can't be changed later.

You land in the **Sinch Build Dashboard**.

> **First time here? Answer the "Which product would you like to start with?" screen.**
> A full-page list appears the first time (Messaging, Voice, Verification, ...).
> Choose **Voice** and click **Get started**. If you don't, the Numbers and Settings
> pages look like they load forever (empty white page) — pick a product and they work.

## 2. Accept the terms

In the Sinch **Build Dashboard** (<https://dashboard.sinch.com>), open
**Voice & Video → Programmable Voice** in the left menu. It's labelled **BETA** — the
first time it opens a **Beta Terms and Conditions – Voice API v2** panel: tick the
box and click **Accept & Continue**.

A default voice "service" called **My first service** is created for you
automatically — that's the container your number and its call script belong to.

![Programmable Voice → Services](screenshots/05-services-list.png)
![The My first service page](screenshots/06-service-page.png)

## 3. Activate your free test number

Your free test number is waiting for you:

1. Go to **Numbers → Get virtual numbers** in the left menu, or open
   <https://dashboard.sinch.com/numbers/buy-numbers?show=get-test-number&redirect=numbers/overview>.
2. In the **Activate your free test number** box, click **Activate**. The next screen
   shows the number you'll get, **0 USD/month**, the features (SMS + voice) and the
   terms — click **Get free test number**.

   ![The free test number offer](screenshots/20-activate-test-number.png)
3. You now have a real US phone number you can call (its page opens, showing the
   number). You can't buy extra numbers during the trial — the test number is the one.

   ![Numbers → Your numbers](screenshots/17-numbers-list.png)

**Point the number at your voice service (one-time, 30 seconds):**

1. On the number's page, open the **Voice** tab.
2. The **App ID** row shows a default test application. Click **Edit** next to it.
3. In the dropdown pick **My first service (Programmable Voice)** — the default
   service from step 2 — then click **Save**.
4. The row now shows **Next App ID: My first service** and **Provisioning: Pending**.
   That's normal — it finishes in the background while you do the next sections.

   ![The number's Voice tab — Voice Configuration and App ID](screenshots/18-number-voice-tab.png)
   ![Pick My first service (Programmable Voice) in the App ID dropdown](screenshots/19-number-app-id-dropdown.png)

> **Trial limits, so there are no surprises:** one call at a time; each call is capped
> at a few minutes; the test number receives calls for your first two weeks; outbound
> calls only go to numbers you've verified (the one you signed up with is already
> verified).

## 4. Get your keys (needed for the optional terminal scripts)

You **do not** need keys to make your first call if you paste the call script into the
dashboard (Part 7). But grab them now — they let the helper scripts configure Sinch for
you, and they're how every Sinch API call is authenticated.

1. Go to **Settings → Access Keys** in the left menu (or open
   <https://dashboard.sinch.com/settings/access-keys>).
2. Click **Create access key**. Give it a name like `voice-relay`, then click
   **Create**.
3. Copy the **Key ID** and the **Key Secret** into a safe note. **The secret is shown
   only once** — when you click **Close** it's gone. If you lose it, delete the key
   and make a new one.
4. Your **Project ID** is on the same Access Keys page (the **Project ID** box, e.g.
   `My first project`). You can also see it in **Voice → Getting Started → Auth
   details**, next to the Service ID.

   ![Access Keys page](screenshots/07-access-keys.png)
   ![Create Access Key dialog](screenshots/08-create-access-key.png)
   ![Voice → Getting Started → Auth details](screenshots/04-auth-details.png)

Keep all three together in a safe note for now — you'll paste them into a file called
`.env.sinch` in Part 8. The names map like this:

| Sinch dashboard | What it is | Goes in the file as |
|---|---|---|
| Project ID | Your Sinch project | `PROJECT_ID` |
| Key ID | Your access key's ID | `KEY_ID` |
| Key Secret | Your access key's password | `KEY_SECRET` |

**That's all for Sinch for now** — leave the dashboard open; we'll come back in Part 7.

---

# Part 2 — NVIDIA: your free AI key

1. Go to <https://build.nvidia.com> and click **Login** (top right). In the **"Sign
   In to Get Started with NVIDIA AI"** box type your email → **Next**.
   - **New to NVIDIA?** It opens NVIDIA's **Create Your Account** page: choose a
     password (twice), click **Create Account**, and finish any verification prompt
     it shows. This also enrols you in the free NVIDIA Developer Program.
   - **Already have an account?** Enter your password — or use **More Signup
     Options** (Google / Apple / Microsoft / Discord / Facebook) to sign in with one
     of those instead.
   On your first visit a cookie banner and a **"Before You Use AI Models"** notice may
   appear — click **Reject Optional** (or **Accept All**), then **Acknowledge &
   Continue**.

   ![Sign In to Get Started with NVIDIA AI](screenshots/11-nvidia-sign-in.png)
   ![NVIDIA Create Your Account](screenshots/12-nvidia-create-account.png)
2. Open the **Models** page. In the **Filters** panel on the left, switch on **Free
   Endpoint**, then click **Apply**. Those are the models included in the free tier.

   ![Models page with the Free Endpoint filter applied](screenshots/09-models-free-endpoint.png)
3. Pick a chat model and click it. **Use `nvidia/nemotron-3.5-bolt-e4b`** — that is
   the model this guide was tested with: it answers straight away (~0.5 seconds) with
   no hidden "thinking" step. Avoid `nvidia/nemotron-3.5-lightning-30b-a3b` for a
   phone bot: it is a reasoning model and, by default, spends its whole reply on
   hidden reasoning and returns nothing to say out loud (unless thinking is switched
   off with `chat_template_kwargs.enable_thinking=false`).
4. On the model page, click **Generate API Key** (to the right of the code sample; the
   same button is in the **Help Center → Getting Started** panel). Once you are
   signed in the code sample itself shows your key as `api_key = "nvapi-..."` — copy
   it (it starts with `nvapi-`) and store it like a password: anyone who has it can
   use your quota.
5. Note the model's **Model ID**: it is the last two parts of the page's web address.
   On `https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b`, the Model ID is
   `nvidia/nemotron-3.5-bolt-e4b`. Model names change over time — always copy the ID
   from the page's address today.

   ![The model page with its code sample and Generate API Key](screenshots/10-model-page.png)

Two things to know about the free tier:

- Most models allow up to about **40 requests per minute** — plenty for testing, not
  meant for a busy real phone line.
- NVIDIA **records prompts and replies** to improve its products. That means: don't
  tell the bot secrets, and don't use it for private business or personal data.

> **Prefer no account at all?** You can run an AI model on your own computer with
> [Ollama](https://ollama.com) instead (`PROVIDER=ollama`, `MODEL=llama3.1:8b`). It's
> free and private, but the computer has to be reasonably modern and the first reply
> is slower. The README covers it.

---

# Part 3 — ngrok: your free tunnel

The tunnel is a small program that lets Sinch reach the server on your computer. You
don't need to understand networking — just do these three steps.

1. Go to <https://ngrok.com> and **Sign up** (free). One-click **Sign up with GitHub**
   or **Sign up with Google** works, or fill in Name, Email and Password, tick the
   terms box, then click **Sign up**.

   ![ngrok sign-up page](screenshots/13-ngrok-signup.png)
2. Get the program from <https://ngrok.com/download> — choose your computer:
   - **Mac — Download tab:** download the macOS file, double-click it to unzip, and
     drag the `ngrok` file into your home folder (the folder named after you, next to
     Desktop). A file there is **not** on your system's path, so use `~/ngrok` in the
     commands below (for example `~/ngrok http 8765`).
   - **Mac — Homebrew tab:** if you already use Homebrew, run the
     `brew install ngrok` command it shows — then plain `ngrok` works.
   - **Windows:** download, unzip, and put `ngrok.exe` in your project folder. Use
     `ngrok.exe` wherever this guide says `ngrok`.

   ![ngrok download page for macOS](screenshots/14-ngrok-download-mac.png)
3. Your ngrok dashboard shows a one-line command like
   `ngrok config add-authtoken 2abc...`. Copy it, paste it into Terminal (Part 4 shows
   how to open Terminal), adding the right prefix — on Mac with the home-folder
   download that means `~/ngrok config add-authtoken 2abc...`; on Windows
   `ngrok.exe config add-authtoken 2abc...`; with Homebrew, plain `ngrok`. Press Enter.
   You only ever do this once.

**Don't start ngrok yet** — you'll do that in Part 7, after the server is running.

> **One honest quirk:** the free ngrok address **changes every time you restart it**.
> You'll paste the new address into Sinch each time it changes. If you keep the
> computer on and ngrok running, the address stays the same.

---

# Part 4 — Python and the project files

## 1. Open Terminal

- **Mac:** press `Cmd + Space`, type `terminal`, press Enter.
- **Windows:** open the Start menu, type `PowerShell`, press Enter.

A black window with a blinking cursor opens. You'll paste commands into it — paste
with `Cmd + V` (Mac) or `Right-click` / `Ctrl + V` (Windows), then press Enter.

## 2. Check Python — install a newer one only if you need to

1. In Terminal, type `python3 --version` (Windows: `python --version`) and press
   Enter.
   - If it says **3.10 or higher**, Python is ready — go to section 3.
   - If it says **3.9** (that is macOS's built-in Python) or lower, install the
     current one: go to <https://www.python.org/downloads/>, download the big button
     for your computer (Mac or Windows), run the installer and keep clicking
     Continue / Agree / Install. **Windows:** on the first screen tick **"Add
     python.exe to PATH"** before Install. Then close Terminal, open a fresh one, and
     check `python3 --version` again.

## 3. Get the project files

The code lives in a public GitHub project: <https://github.com/uncnate86/voice-relay-agent>.
Pick whichever option is easier:

**Option A — no extra software (easiest):**

1. Open <https://github.com/uncnate86/voice-relay-agent> in your browser.
2. Click the green **Code** button → **Download ZIP**. It lands in your Downloads folder.
3. Double-click the ZIP to unzip it.
4. In Terminal, paste:
   - **Mac:**
     ```bash
     cd ~/Downloads/voice-relay-agent-main
     ```
   - **Windows (PowerShell):**
     ```powershell
     cd ~\Downloads\voice-relay-agent-main
     ```

**Option B — with `git` (if you have it):**

```bash
cd ~/Documents
git clone https://github.com/uncnate86/voice-relay-agent.git
cd voice-relay-agent
```

(Mac may say "install command line developer tools" — click Install, wait, then run
the two lines again.)

## 4. Install what the server needs

Paste this whole block into Terminal and press Enter. You'll see lots of downloading
text; wait until it stops and you get your prompt back.

**Mac:**

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

---

# Part 5 — give your AI its settings

1. Still in the project folder in Terminal, make your own settings file from the
   template:

   **Mac:** `cp .env.example .env` then `open -e .env`
   **Windows:** `copy .env.example .env` then `notepad .env`

   This opens the file in a text editor.

2. Replace **everything** in the file with exactly this, filling in your two values:

   ```bash
   PROVIDER=openai-compatible
   LLM_BASE_URL=https://integrate.api.nvidia.com/v1
   API_KEY=nvapi-PASTE-YOUR-NVIDIA-KEY-HERE
   MODEL=PASTE-THE-MODEL-ID-FROM-NVIDIA
   TEMPERATURE=0.7
   MAX_TOKENS=450
   GREETING=Hello! You've reached my AI phone line. How can I help?
   PORT=8765
   ```

   - `API_KEY`: the NVIDIA key from Part 2 (starts with `nvapi-`).
   - `MODEL`: the exact Model ID from Part 2 (for example
     `nvidia/nemotron-3.5-bolt-e4b`).
   - `GREETING`: the first sentence the caller hears. Keep it short — one sentence.

   There is a short video in the project (`voice-relay-explainer.mp4`) if you want to
   see how the pieces move.

3. Save the file (`Cmd + S` on Mac, `Ctrl + S` on Windows) and close the editor.

4. **Want a different personality or job for your assistant?** Open `system_prompt.md`
   in the same way and rewrite it in plain English (for example: "You are the
   receptionist for Joe's Plumbing. You answer questions about opening hours and take
   messages."). Save it. The assistant re-reads it every time you start the server.

> **Your NVIDIA key is the only secret in your setup.** It lives in `.env` on your
> computer and is never sent to GitHub. Don't share that file, screenshot it, or paste
> its contents in a chat.

---

# Part 6 — start the server and test it without a phone

You'll use **two** Terminal windows from here on: one for the server (the brain), one
for the tunnel.

**Window 1 — start the server:**

```bash
cd ~/Downloads/voice-relay-agent-main        # or wherever you unzipped/cloned it
```

```bash
# Mac
./.venv/bin/python server.py

# Windows
.venv\Scripts\python server.py
```

You should see:

```text
[*] Provider: openai-compatible  Model: ...  Temp: 0.7  MaxTokens: 450
[*] Agent Relay listening on ws://0.0.0.0:8765
```

**Leave this window alone** — it's your AI's brain. Closing it = hangup.

**Window 2 — prove it works before going near a phone:** open a new Terminal window
(Mac: `Cmd + N` or `Cmd + T`; Windows: open another PowerShell window), `cd` to the same
folder, then run the fake-caller test:

```bash
# Mac
./.venv/bin/python smoke_test.py ws://127.0.0.1:8765

# Windows
.venv\Scripts\python smoke_test.py ws://127.0.0.1:8765
```

This pretends to be Sinch: it connects, hears the greeting, asks a question, and
checks the AI answers. If it ends with **`SMOKE OK — full round-trip works`**, your
server and NVIDIA key both work. If not, jump to **If something goes wrong** below
and fix it now — before the phone enters the picture.

![The smoke test result in Terminal](screenshots/16-smoke-test-terminal.png)

---

# Part 7 — open the tunnel and connect Sinch

**Window 2 — start the tunnel:** (stop the smoke test first if it's still waiting;
`Ctrl + C` stops anything.)

```bash
ngrok http 8765          # Homebrew install, or Windows with ngrok.exe in this folder
~/ngrok http 8765        # Mac, if you dragged ngrok into your home folder
```

(On Windows use `ngrok.exe http 8765`.) ngrok shows a **Forwarding** line like:

```text
https://abc123.ngrok-free.app -> http://localhost:8765
```

**Your relay address is that address with `wss://` instead of `https://`:**

```text
wss://abc123.ngrok-free.app
```

(No slash at the end. Copy it carefully — one typo and Sinch can't reach you.)

**Now tell Sinch to send calls to it:**

1. Back in the Sinch Build Dashboard, open **Voice & Video → Programmable Voice
   (BETA) → Services** and click **My first service** (the service your number
   points at from Part 1).
2. Open the **Configure call behaviour** tab. **Predefined call behaviour** (the one
   that says "Selected") is what you want — scroll down to the **SVAML script
   (JSON)** editor.

   ![The Configure call behaviour tab with the SVAML script editor](screenshots/15-call-behaviour-editor.png)
3. Click into the editor, select everything, delete it and paste this **exactly**,
   replacing `wss://abc123.ngrok-free.app` with your address:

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
             "endpoint": "wss://abc123.ngrok-free.app",
             "ttsVoice": "Emma",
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
   ```

   What the fields mean: `endpoint` is your tunnel address (must start `wss://`, no
   slash at the end); `ttsVoice: "Emma"` is the voice that reads the replies;
   `sttLanguage: "en-US"` is the language callers speak.

4. Click **Save configuration**. Now **wait about 10 minutes** — the page says so
   too: "changes to call behavior may take up to 10 minutes to propagate across all
   regions." Calling sooner can ring, beep, and hang up. This wait is the number-one
   cause of "it doesn't work".

5. **Call your Sinch test number from your phone.** You should hear the greeting, ask a
   question, and get an answer. In Window 1 you'll see the live transcript scroll by.

**If the call works: congratulations — you built an AI phone line.** To hang up the
whole thing, press `Ctrl + C` in both windows (or just close them).

---

# Part 8 — after the first call

## Every time you want it running

Two windows, two commands:

1. **Window 1:** `cd` to the project folder, then `./.venv/bin/python server.py`
   (Windows: `.venv\Scripts\python server.py`).
2. **Window 2:** `ngrok http 8765` (Mac with the home-folder download: `~/ngrok http 8765`; Windows: `ngrok.exe http 8765`).
3. Look at the ngrok **Forwarding** address. If it's the same as what's in Sinch, call
   and go. If it changed (it does on every ngrok restart), paste the new `wss://`
   address into the Sinch service's call behaviour (Configure call behaviour → SVAML script) and wait ~10 minutes.

When you're done for the day, close both windows. Nothing runs, nothing bills.

## Watch the call live (optional)

The project includes a live console — a page that shows the caller's words, the AI's
reply (with speed and token counts), and the spoken answer as they happen:

```bash
./.venv/bin/python serve_consoles.py
```

Then open <http://127.0.0.1:8877> in your browser while you call. It only listens on
your own computer (don't expose it to the internet).

## Optional: let the scripts configure Sinch for you

If you'd rather not paste the script into the dashboard — or you want to make calls with
the Sinch API later — put your keys (from Part 1, step 4) into a second settings file:

```bash
cp .env.sinch.example .env.sinch
open -e .env.sinch             # Windows: notepad .env.sinch
```

Fill in `PROJECT_ID`, `KEY_ID`, `KEY_SECRET`, `SINCH_NUMBER` (your test number in
`+1...` form) and `RELAY_WSS_URL` (your current `wss://...` tunnel address). Save. Then,
from the project folder:

```bash
./list-services.sh     # lists your Sinch voice services; pick yours (press Enter) → saves SERVICE_ID
./apply-relay.sh       # pushes the same call script to that service
./check.sh             # health check: server, tunnel, model → look for 3 ✓ (server / provider / smoke)
```

(These are Mac/Linux shell scripts — on Windows use the dashboard paste in Part 7
instead. `check.sh` needs `RELAY_WSS_URL` in `.env.sinch` to test through the tunnel.
Its last three checks — the `[caller]`/`[emma]` log markers and the live console —
only pass if you set up the optional console / always-on setup described in
`README.md`; with a plain Terminal window the first 3 ✓ are the ones that matter.)

## Optional: using an AI coding assistant? Add the Sinch Skills

If you use an AI coding assistant — Claude Code, Codex, Cursor, Gemini CLI, GitHub
Copilot, Windsurf — Sinch publishes free "skills" it can read: short instruction files
that teach your assistant the Sinch APIs (authentication, Voice API v2, Voice Relay,
Numbers API, SDKs) so it uses the current API instead of guessing. Optional — nothing
above needs them.

You need Node.js (with `npm`) for the installer. In the project folder:

```bash
npx skills add sinch/skills
```

That installs Sinch's skills into the project for your tool to pick up (`npx skills
list` shows them). To install only the ones this project uses:

```bash
npx skills add sinch/skills --skill sinch-voice-api-v2 sinch-numbers-api sinch-authentication sinch-sdks
```

Then ask your assistant in plain English — for example, "using the Sinch Voice API v2
skill, update my service's call behaviour to a STATIC Voice Relay pointing at
`wss://…`". It reads the skill and works against Sinch's real endpoints.

**What they help with — and what they don't.** They help on the API/code side: voice
services and call behaviour, Numbers API calls, auth and SDK setup, and any changes
you make to `server.py` later. They do **not** help with the dashboard-only steps in
this guide — sign-up (Part 1), the first-run "Which product…?" screen, activating the
test number, pointing the number at **My first service**, or pasting the call script
(Part 7). Those are still click-and-paste, as written above. The installer may show a
security notice about the skills (it flags how the instructions mention keys and
caller speech) — read it, and skip this optional section if you'd rather not add them.

## When the free trial ends

The two-week test number and trial credits are finite. To keep a real line running:
add a payment method in the Sinch dashboard, rent a number, and keep going. Usage is
pay-as-you-go — see <https://sinch.com/voice/pricing/>. The NVIDIA key stays free for
prototyping; if you outgrow it, any OpenAI-compatible paid endpoint or a local Ollama
model works with the same file (see the README).

---

# If something goes wrong (plain-English triage)

| What happens | What it means | What to do |
|---|---|---|
| The fake-caller test says `SMOKE OK` | Server + NVIDIA key work | Go to Part 7. |
| Smoke test fails with an error about `API_KEY` | Missing or wrong key in `.env` | Check it starts with `nvapi-` and the file looks exactly like Part 5. Save and restart the server. |
| Smoke test fails with `model not found` / 404 / "not available" | Your Model ID is wrong or no longer offered free | Go back to build.nvidia.com, pick a model with a **Free Endpoint**, copy the exact ID into `.env`, restart the server. |
| Smoke test fails with `401` / unauthorized | The NVIDIA key is wrong or expired | Generate a new key at build.nvidia.com and update `.env`. |
| Smoke test fails with "can't connect" | The server isn't running, or you're in the wrong folder | Make sure Window 1 shows "listening on ws://0.0.0.0:8765" and that both windows are in the project folder. |
| Call beeps and hangs up instantly | Sinch can't reach your computer, or the script on the service is wrong | Is ngrok still running and showing a Forwarding address? Does the Sinch endpoint start `wss://` with no trailing slash? Did you change it in the last 10 minutes? Wait and retry. |
| Call answers but is silent, then ends | Mid-update (the 10-minute rule), or the greeting is very long | Wait 2–3 minutes and call again. Keep `GREETING` to one short sentence. |
| Silence right after changing a setting or restarting | Sinch needs time to settle | Wait, then call. Never re-edit in the minute after a failure. |
| Tunnel address changed on its own | Free ngrok rotates addresses per restart | Paste the new `wss://` address into Sinch, wait ~10 minutes. |
| It answered but talks in circles, reads out "thinking", or is very slow | The model is a reasoning model (many free ones are) and its thinking step is on | Go back to build.nvidia.com and try another Free Endpoint model, or run Ollama locally with `OLLAMA_THINK=0`. |
| `zsh: command not found: ngrok` | The ngrok file isn't on your system's path | Use `~/ngrok` (Mac, home-folder download) or `ngrok.exe` (Windows), or install with Homebrew (`brew install ngrok`). See Part 3. |
| `pip install` fails with errors mentioning Python 3.9 | You are on macOS's built-in Python 3.9 | Install current Python from python.org (Part 4, step 2), open a fresh Terminal, delete the `.venv` folder, and repeat Part 4's install block. |
| You get a "limit" or "quota" error from NVIDIA | Free-tier rate limit | Wait a minute; if it persists, try another Free Endpoint model. |
| `python3: command not found` (Mac) | Python isn't installed | Install from python.org (Part 4, step 2) and open a fresh Terminal. |
| `.venv/bin/pip: No such file or directory` | The Python setup step didn't run | Re-run the Part 4 install block from the project folder. |
| The console page is blank | You opened it before the server logged anything, or the wrong page | Start `serve_consoles.py`, make a call, then open <http://127.0.0.1:8877> again. |

**Golden rule: change one thing → save/restart → wait → test → then change the next.**

---

# Cheat sheet — what lives where

| Thing | Where | Secret? |
|---|---|---|
| Phone number + call script | Sinch Build Dashboard | no |
| Sinch keys (`PROJECT_ID`, `KEY_ID`, `KEY_SECRET`) | `.env.sinch` on your computer | **yes** |
| NVIDIA key | `.env` on your computer | **yes — treat like a password** |
| Tunnel address | ngrok window (changes on restart) → Sinch call behaviour | no |
| The server program | your `voice-relay-agent` folder | no |
| The assistant's personality | `system_prompt.md` in that folder | no |
| Health check | `./check.sh` (Mac/Linux) | no — want "READY FOR THE CALL" |

**Words you might see, in one line each**

- **Terminal** — the text window where you paste commands.
- **`.env` file** — a plain text file of settings for the program; `.env.sinch` holds
  your Sinch keys. Never share either file.
- **LLM / model** — the AI that writes the replies ("large language model").
- **API key** — a long password that lets a program use a service.
- **Tunnel / endpoint** — a public web address (`wss://...`) that forwards to your computer.
- **SVAML** — Sinch's name for the little call-routing script you paste in Part 7.
- **STT / TTS** — speech-to-text (Sinch writing down what the caller says) and
  text-to-speech (Sinch reading the reply aloud).

---

*Found a step that no longer matches what you see? Sinch and NVIDIA update their
dashboards without notice — open an issue on the repository and say which step and
what you saw. Everything else technical (providers, Ollama, the live console,
always-on setup) is in [`README.md`](../README.md) and
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md).*
