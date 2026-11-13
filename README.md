# Shiro — AI Desk Companion

Shiro is a talking desk companion with an expressive dog face. An iPhone provides
the face, microphone, speaker, and touch controls; a Mac runs speech recognition,
conversation, memory, and the web server. Put the phone on a charging stand and
tap the face to talk.

## Features

- Five expressions: happy, curious, sleepy, surprised, and sad.
- Tap the face to start recording and tap again to send, or hold the talk button.
- Optional “Hey Shiro” hands-free activation, checked locally on the Mac.
- Landscape layout with the dog on the left and replies and controls on the right.
- Installable iPhone Home Screen web app with a dog icon and screen wake lock.
- Claude replies with an automatic local Ollama fallback.
- Date-aware web retrieval for stocks, weather, news, and explicit lookup requests, with source links.
- Local speech recognition with faster-whisper; no cloud transcription service.
- Edge TTS voice with an offline macOS voice fallback.
- Short replies, with emoji and emoticons filtered before speech.
- Recent conversation history and remembered facts that survive server restarts.
- macOS login startup, automatic server recovery, and managed updates.

## Architecture

```mermaid
flowchart LR
    Phone["iPhone: dog face, microphone, speaker"] -->|Audio over HTTPS| Server["Mac: FastAPI on port 8443"]
    Server --> STT["Local faster-whisper"]
    STT --> Brain["Brain and memory"]
    Brain --> Claude["Claude API"]
    Brain -. fallback .-> Ollama["Local Ollama"]
    Claude --> Voice["Edge TTS / macOS voice"]
    Ollama --> Voice
    Voice -->|Reply, mood, and MP3| Phone
```

The phone records a complete message, uploads it, and plays the returned reply.
By default, Shiro listens when you start a recording; recordings are capped at
30 seconds. Optional wake-word mode keeps the microphone active while the app
is visible and checks speech on the Mac.
The installed Home Screen app uses this same architecture, so the Mac must remain
running and reachable on the home network.

## Requirements

- A Mac with Python 3.12 and Homebrew.
- An iPhone with Safari on the same Wi-Fi network; tested with an iPhone 15 Pro on iOS 26.
- Ollama and its `llama3.2` model for local replies and fallback.
- An Anthropic API key with API credit for Claude replies.
- `mkcert` for trusted HTTPS and iPhone microphone access.

For the full setup, certificate trust, and charging-stand instructions, follow
the [personal Mac runbook](desk-companion/PERSONAL_MAC.md). The Raspberry Pi
instructions in the older subdirectory README describe the original scaffold.

## Quick start: local development

```bash
brew install python@3.12
git clone https://github.com/samarthjmodi/AI-Desk-Companion.git
cd AI-Desk-Companion/desk-companion
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
VIDUR_ENV=dev scripts/run.sh
```

Open **http://localhost:8443** on the Mac. Development mode uses canned replies,
a mock transcript, and the local macOS voice, with no API key or cloud requests.

## Live use on the iPhone

1. Install and open Ollama, then download its model:

   ```bash
   brew install mkcert
   brew install --cask ollama
   ollama pull llama3.2
   ```

2. Edit `desk-companion/.env` yourself. Set `LLM_PROVIDER=hybrid` and add your
   `ANTHROPIC_API_KEY`. Other defaults are documented in [.env.example](desk-companion/.env.example).

3. Follow [Phase 2 of the runbook](desk-companion/PERSONAL_MAC.md#phase-2-the-iphone-becomes-the-face)
   to generate the Mac certificate, install `rootCA.pem` on the iPhone, and enable
   full trust. Keep the CA's private key on the Mac.

4. From `desk-companion/`, start the HTTPS server:

   ```bash
   VIDUR_ENV=prod scripts/run.sh
   ```

5. Open `https://<your-mac-hostname>.local:8443` in iPhone Safari and allow microphone
   access. Tap the face, speak, then tap again to send. The button also supports
   hold-to-talk.

6. For an app-style window, use Safari's **Share → Add to Home Screen → Open as
   Web App**, then launch the new Shiro icon. Keep Shiro open with the phone
   unlocked. Guided Access and its Display Auto-Lock setting can keep it on the
   companion screen while docked.

The Whisper model downloads on first use. Cloud replies and Edge TTS need internet
access; Ollama and the macOS voice provide local fallbacks.

## Information retrieval

Ask questions such as “What was Google's stock price as of yesterday?”, “What is
the latest news about NASA?”, or “Look up tomorrow's weather in San Francisco.”
Shiro routes current-information questions to Claude's web search tool using the
existing Anthropic API key. Ordinary conversation stays on the normal fast path.

Relative dates use `VIDUR_TIMEZONE` (default `America/Los_Angeles`). For stock
questions, Shiro requests a dated closing price, names the ticker and currency,
and uses the prior trading session if the requested day was closed. An unspecified
Google share class defaults to Alphabet Class A (`GOOGL`); ask for `GOOG` to use
Class C. Stock searches are limited to established financial domains. This is
web retrieval, not a real-time exchange-price feed.

Cited sources appear as links below the reply and are not read aloud. If a lookup
fails or returns no cited evidence, Shiro says it could not verify the answer;
it does not ask the offline model to invent a quote. Retrieved facts are not
saved in the personal profile.

Optional environment settings (the defaults work without editing `.env`):

| Setting | Default | Purpose |
| --- | --- | --- |
| `WEB_SEARCH_ENABLED` | `true` | Enable live lookup requests |
| `WEB_SEARCH_MAX_USES` | `2` | Search limit per question (clamped to 1–5) |
| `WEB_SEARCH_TIMEOUT_S` | `45` | Timeout for a lookup request |
| `VIDUR_TIMEZONE` | `America/Los_Angeles` | Resolve dates such as yesterday |

Anthropic bills web search separately from model tokens: currently $10 per 1,000
searches. A question can perform more than one search. See [Anthropic's web search
pricing](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool#usage-and-pricing).
Development mode remains offline, and local-only Ollama mode cannot perform live lookups.

## Start automatically at Mac login

Once HTTPS is configured, run from `desk-companion/`:

```bash
.venv/bin/python scripts/install_launch_agent.py
```

The installer sets up the current user's `com.vidur.server` launch agent, stops a
manual server if needed, and starts production mode. No `sudo` is required.
macOS restarts the service if it exits. While running on AC power, Shiro prevents
system sleep; the display may still sleep. Keep the laptop plugged in with its lid open.

```bash
# Service status
launchctl print gui/$(id -u)/com.vidur.server

# Restart the service
launchctl kickstart -k gui/$(id -u)/com.vidur.server

# Update code, install dependencies, and restart a running service
scripts/update.sh
```

Logs are written to `~/Library/Logs/vidur.log`.

## Memory and privacy

- The last 12 conversation turns are kept in RAM and reset when the server restarts.
- Durable facts are saved in `desk-companion/data/profile.json`. Development mode
  uses a separate `profile.dev.json`.
- Transcription runs on the Mac. Claude receives conversation text and remembered
  facts; Edge TTS receives the reply text when its network voice is used.
- This is a single-user home-network application with shared conversation memory.
- API keys, certificates, personal data, and the virtual environment are ignored
  by Git and remain local.

## Tests

From `desk-companion/`:

```bash
.venv/bin/python -m unittest discover -s tests -v
node tests/test_face.js
```

The browser interaction tests require Node.js. For an interactive microphone,
transcription, provider, and voice check, run `.venv/bin/python scripts/check_setup.py`.

## Project layout

| Path | Purpose |
| --- | --- |
| `desk-companion/companion/` | Server, providers, speech, personality, and memory |
| `desk-companion/web/` | Phone interface, app manifest, and icons |
| `desk-companion/configs/default.yaml` | Personality, voice, and conversation settings |
| `desk-companion/scripts/` | Run, update, setup checks, and login-agent installation |
| `desk-companion/deploy/` | Service configuration templates |
| `desk-companion/tests/` | Python and browser interaction regression tests |
| [PLAN.md](PLAN.md) | Original phased design |
| [AGENTS.md](AGENTS.md) | Repository instructions for coding agents |

## License

Shiro's source code is available under the [MIT License](LICENSE).
Third-party dependencies and models retain their respective licenses.

## Camera greetings

On the iPhone, keep Shiro open and unlocked on the stand, tap **Enable camera**,
and allow the front camera. The preview and “Camera on” label show when it is
active. Face presence is detected on the personal Mac with Apple's Vision
framework: small JPEG snapshots travel over the existing local HTTPS connection
about once per second. Images are processed in bounded memory, never saved or
sent to Claude. Anonymous face descriptors return to the phone for temporary
comparison; they are not assigned names or saved to a database. Descriptors are
forgotten when the camera stops, and inactive comparisons expire after five minutes.

Shiro says “Hi there! Good to see you.” after seeing the same visitor in two
frames. A different visitor can get a greeting even while you remain in view,
with eight seconds between greetings. Each visitor has a separate one-minute
cooldown and must be absent for 15 seconds before being greeted again. Greetings
wait while you record, receive, or replay an answer. Face comparison is approximate;
look toward the camera in good light for the most reliable results. Up to four
faces are compared per frame. No Claude request is needed; the normal voice service
synthesizes the fixed greeting once per server run and caches its audio in RAM.

Tap **Disable camera** to stop capture. Switching apps, locking the phone, or
leaving the page also stops capture; tap **Enable camera** when you return.
Camera access starts off after every page load. Keep your face reasonably lit
and in view of the front camera. Face detection currently requires macOS;
install updated dependencies with `pip install -r requirements.txt`, then run
`.venv/bin/python scripts/setup_face_model.py` from `desk-companion/` once. This
downloads the public SFace model (37 MB) into ignored `data/models/` and verifies
its SHA-256 before installing. The model is [Apache-2.0 licensed](desk-companion/licenses/SFACE-LICENSE.txt);
see the [OpenCV SFace model](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface).


## “Hey Shiro” hands-free mode

Refresh the iPhone app and tap **Enable “Hey Shiro”**, then allow microphone
access. The label **Microphone on** shows when it is active. Say “Hey Shiro,”
wait for **Listening…**, and give your instruction. Pause for about 1.2 seconds
to send it automatically. You can also say the phrase and instruction together,
for example, “Hey Shiro, what is your name?” Overlapping audio windows preserve
the start of the instruction while recognition finishes.

This mode uses the existing local faster-whisper model on the Mac; no additional
key or subscription is needed for wake checks. Recognition can take a couple of
seconds and works best in a quiet room. Speech windows (up to three seconds) go
over the local HTTPS connection to the Mac and are transcribed in memory. Passive
wake transcripts never go to Claude or conversation memory and are not logged.
Only a verified, activated instruction enters the usual response pipeline and
incurs normal provider usage. The wake phrase and preceding audio are stripped
from its transcript before the brain receives it.

The phone must remain unlocked with Shiro open. This does not register a
system-wide Siri trigger. Switching apps, locking the phone, leaving the page,
or tapping **Disable “Hey Shiro”** stops capture and clears buffered audio.
Enable it again to resume. No instruction within eight seconds cancels listening;
recordings have a 30-second cap. Detection pauses during manual recordings,
replies, and camera greetings, then resumes after a short delay so Shiro does
not wake itself. Tap and hold controls remain available, sharing the active mic.
