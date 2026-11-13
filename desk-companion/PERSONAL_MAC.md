# Personal Mac runbook

Everything the personal Mac needs to do, in order. The personal Mac runs Shiro's brain: Claude with an Ollama fallback, local speech-to-text, and the voice. The personal iPhone is the face, mic, speaker, and button; it opens one web page served by this Mac over the home Wi-Fi.

Read `AGENTS.md` at the repo root first. All paths below are relative to `desk-companion/` unless they start with `~`.

## Current state of the code

The Mac serves the iPhone interface over trusted HTTPS on port 8443. Local
faster-whisper transcribes recordings; Claude answers with an Ollama fallback;
Edge TTS speaks replies with a local macOS voice fallback.

The phone shows an expressive dog with five moods. Tap the face to start a
recording and tap again to send, or use the hold-to-talk button. In landscape,
the dog is on the left and replies and controls are on the right.

The interface can be installed through Safari's Share, Add to Home Screen,
Open as Web App. Its manifest and dog icons are served from `/app/`. The app
requests a screen wake lock while it is visible; keep the phone unlocked and
Shiro open on the charging stand.

Conversation history holds the last 12 turns in RAM. Remembered personal facts
are stored locally in ignored `data/profile.json` and loaded after restart.
Development mode uses canned replies and a separate `data/profile.dev.json`.

Start the live server with `VIDUR_ENV=prod scripts/run.sh`. Automatic startup
at Mac login is configured by the Phase 4 installer below. The pygame desktop loop remains
available alongside the phone interface.

---

## Phase 0: Set up this Mac

1. Homebrew. If `brew` is missing, the owner runs the installer (it needs their password), then the two `brew shellenv` lines it prints:

   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. Tools:

   ```bash
   brew install git python@3.12 gh mkcert
   brew install --cask ollama
   ```

3. The owner opens the Ollama app once, then:

   ```bash
   ollama pull llama3.2
   ```

4. Repo-local git identity, in `~/AI-Desk-Companion`:

   ```bash
   git config user.name "Samarth Modi"
   git config user.email "samarthjmodi@gmail.com"
   ```

5. Python environment, in `~/AI-Desk-Companion/desk-companion`:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

6. The owner adds `ANTHROPIC_API_KEY=sk-ant-...` to `.env` by hand and sets a monthly spend limit in the Anthropic Console under Settings, Limits.

7. Print the Mac's network name and keep it for Phase 2:

   ```bash
   echo "$(scutil --get LocalHostName).local"
   ```

8. The owner confirms the iPhone is on iOS 16 or newer and on the same home Wi-Fi as this Mac, not a guest network.

**Done when:** `ollama run llama3.2 "say hi"` answers, and `python -c "import anthropic, faster_whisper, fastapi, edge_tts"` succeeds inside the venv.

---

## Phase 1: The brain

1. `companion/config.py`: add `VIDUR_ENV` (`dev` or `prod`). `dev` forces a mock brain, a mock transcript, and the macOS `say` voice, with no keys and no network. `prod` uses the real services. Replace the OpenAI settings with the ones in step 7.
2. `companion/main.py`: start cleanly with no OpenAI key.
3. New `companion/providers.py`:
   - `MockProvider`: canned replies that rotate through the moods `happy`, `curious`, `sleepy`, `surprised`, `sad`.
   - `ClaudeProvider`: the `anthropic` SDK. The system prompt goes in Claude's separate `system` field. The model comes from `CLAUDE_MODEL`, defaulting to the current Claude Haiku model ID from Anthropic's docs.
   - `OllamaProvider`: the `openai` client pointed at `OLLAMA_BASE_URL`.
   - `LLM_PROVIDER=hybrid` tries Claude first and falls back to Ollama on a missing key, any error (including running out of credit), or a response slower than `LLM_TIMEOUT_S`.
   - Every reply reports which provider answered.
4. `companion/llm.py`: use the router and keep the last 12 turns of memory.
5. `companion/stt.py`: replace the Whisper API with local `faster-whisper` (`WHISPER_MODEL=base.en`, `int8`, CPU). It must accept both WAV and the `audio/mp4` that iPhone Safari records. Use a mock transcript in dev.
6. `companion/tts.py`: keep `edge-tts`, and fall back to macOS `say` if it fails.
7. `.env.example`: `VIDUR_ENV=dev`, `LLM_PROVIDER=hybrid`, `ANTHROPIC_API_KEY=`, `CLAUDE_MODEL=`, `LLM_TIMEOUT_S=8`, `WHISPER_MODEL=base.en`, `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`, `OLLAMA_MODEL=llama3.2`. Remove every OpenAI key and model line. The owner then copies the new keys into their own `.env`, keeping the Anthropic key.
8. New `companion/say.py`: `python -m companion.say "hello"` gets one reply, prints it with the provider name, and speaks it.
9. New `scripts/check_setup.py`: records 2 seconds from the mic, transcribes it, pings Claude and Ollama, speaks one line, and prints pass or fail for each check.
10. New `scripts/update.sh`: `git pull`, `pip install -r requirements.txt`, and restart the server if it is running.
11. `.gitignore`: add `certs/`, `data/`, and `*.pem`.

**Done when:**

- `VIDUR_ENV=dev python -m companion.say "hello"` speaks a canned reply with no key.
- `VIDUR_ENV=prod python -m companion.say "hello"` reports that Claude answered.
- `ANTHROPIC_API_KEY= VIDUR_ENV=prod python -m companion.say "hello"` reports that Ollama answered.

---

## Phase 2: The iPhone becomes the face

1. New `companion/web.py` with FastAPI:
   - `GET /` serves `web/index.html`.
   - `POST /api/talk` accepts the audio upload, transcribes, replies, synthesizes an mp3, and returns `{ "reply", "mood", "provider", "audio_url" }`.
   - `/static/reply.mp3` is the latest reply.
2. New `web/index.html`, one file with no build step:
   - A big CSS face with the moods idle, listening, thinking, and talking.
   - A full-width hold-to-talk button. Use touch events so holding works on iOS, and mouse events so it also works in a desktop browser.
   - Record with `MediaRecorder`, using the first supported type among `audio/mp4` and `audio/webm`. Switch to listening on press, post on release, show thinking, then play the returned mp3 and show talking.
   - Call `navigator.wakeLock.request("screen")` after the first tap. iOS will not play audio until the page has been tapped once.
3. New `scripts/run.sh`: serves plain HTTP on `localhost:8443` when `VIDUR_ENV=dev`, and HTTPS on `0.0.0.0:8443` when `VIDUR_ENV=prod`. In prod, use the certificate and key that mkcert writes into `certs/`; its file names look like `<name>.local+2.pem` and `<name>.local+2-key.pem`.
4. Test dev mode in this Mac's browser at `http://localhost:8443`. Commit and push.
5. Certificate, once:

   ```bash
   mkcert -install
   mkdir -p certs && cd certs
   mkcert "$(scutil --get LocalHostName).local" localhost "$(ipconfig getifaddr en0)"
   open "$(mkcert -CAROOT)"
   ```

   The owner AirDrops `rootCA.pem` from the opened folder to the iPhone, installs the profile, then turns on full trust under Settings, General, About, Certificate Trust Settings.

6. `VIDUR_ENV=prod scripts/run.sh`. On the iPhone, the owner opens `https://<mac-name>.local:8443`, taps the face once, allows the mic, and talks.

**Done when:** holding the button on the iPhone and speaking plays Claude's reply from the phone's speaker while the face changes. If the mic prompt never appears, the page is not trusted HTTPS; reinstall the mkcert root and turn on full trust.

---

## Phase 3: Personality

1. `configs/default.yaml`: tell the model to start every reply with exactly one tag: `[happy]`, `[curious]`, `[sleepy]`, `[surprised]`, or `[sad]`. Strip the tag before speaking and return it as `mood`. Cap replies at 1 to 3 sentences and `max_tokens` around 200.
2. `web/index.html`: give each mood its own eyes and mouth. Show a small dot in a corner when Ollama answered instead of Claude.
3. New `companion/profile.py`: a `[remember: ...]` tag in a reply saves that fact to `data/profile.json`, which is loaded into the system prompt on startup. Strip the tag before speaking.

**Done when:** the face matches the tone of each reply, and Shiro still knows the owner's name after the server restarts.

---

## Phase 4: Live on the desk

1. New `deploy/com.vidur.server.plist`: a launch agent that runs `scripts/run.sh` with `VIDUR_ENV=prod`, with `RunAtLoad` and `KeepAlive` on, and logs written to `~/Library/Logs/vidur.log`. Install it:

   ```bash
   .venv/bin/python scripts/install_launch_agent.py
   ```

   The installer expands the template to absolute paths for this Mac, stops a
   manually running copy, and loads the per-user launch agent without sudo.
   The service keeps the Mac awake on AC power while Shiro runs; keep the Mac
   plugged in with its lid open. The display can still sleep.

   Service controls:

   ```bash
   launchctl print gui/$(id -u)/com.vidur.server
   launchctl kickstart -k gui/$(id -u)/com.vidur.server
   ```

   `scripts/update.sh` detects the managed service and restarts it through launchd.

2. The owner, on the iPhone:
   - Turns on Guided Access (Settings, Accessibility, Guided Access), opens the page, and triple-clicks the side button to lock the phone to Shiro.
   - Sets Auto-Lock to Never while testing.
   - Puts the phone on a stand, on the charger, at the front of the desk.

**Done when:** after logging in to this Mac, the server is already running, and holding the button on the phone gets an answer.

---

## Daily loop

1. Edit code on whichever machine you're using, test with `VIDUR_ENV=dev`, commit, and push.
2. On this Mac, run `scripts/update.sh`.
3. On the iPhone, pull down to refresh the page and talk.


## Optional camera presence greetings

Implemented after Phase 4. Uses Apple's local Vision framework on this Mac;
update the virtual environment from `requirements.txt`, then run
`.venv/bin/python scripts/setup_face_model.py` before restarting. The public
comparison model lives in ignored `data/models/`; no visitor photos are stored.
No extra API key, image storage, or cloud vision calls are needed.

**Owner check on the iPhone:**

1. Refresh Shiro, then tap **Enable camera** and allow camera access. A small
   front-camera preview and “Camera on” status should appear.
2. Face the phone in good light. After two detections Shiro should say
   “Hi there! Good to see you.” Keep sitting there: it should not repeat.
3. Leave the camera's view for at least 15 seconds. Return after at least one
   minute since the greeting: it should greet you again.
4. Have another person replace you or join you in view, without leaving an
   empty scene for 15 seconds. They should receive their own greeting after
   two stable detections, with at least eight seconds between hellos. Moving
   your head should not be treated as a new visitor. Comparisons are temporary
   and anonymous, with a separate one-minute cooldown per visitor.
5. Talk normally using the face or hold button. Greetings should not interrupt.
6. Tap **Disable camera**: the preview and camera activity should stop. Enable
   it again, then switch apps or lock the phone: capture should stop and remain
   off until you enable it again.

These physical camera, audio, and permission checks require the owner; automated
coverage checks presence timing, invalid/oversized frames, greeting audio
isolation, new versus returning visitors, multiple faces, ambiguous comparisons,
bounded temporary comparison memory, permission denial/cancellation, background
shutdown, and failures.


## Optional “Hey Shiro” activation

Uses the existing Mac speech model without a new key or wake service. Passive
speech windows are processed in memory; only the instruction after a verified
wake phrase reaches the brain. The app must remain visible and unlocked.

**Owner check on the iPhone:**

1. Refresh Shiro, tap **Enable “Hey Shiro”**, and allow microphone access. Check
   that **Microphone on · say “Hey Shiro”** appears.
2. Say “Hey Shiro,” wait for **Listening…**, then ask a question. Stop speaking:
   the recording should send after about 1.2 seconds of silence and speak a reply.
3. Try “Hey Shiro, what is your name?” in one breath. The instruction should be
   preserved, and Shiro should answer once. Saying “Hey Siri” should not trigger.
4. Say only “Hey Shiro,” then stay quiet: after eight seconds it should return
   to waiting without sending a request to Claude.
5. Talk using the face or hold button with wake mode enabled. Enable the camera
   too: Shiro's greetings and replies should not trigger its wake detector.
6. Disable wake mode and check that microphone use stops (unless a separate
   manual recording is active). Enable it again, then switch apps or lock the
   phone: it should stop and stay off until explicitly enabled again.

Automated checks cover exact/negative phrases, confidence filtering, input
limits, no passive provider calls, verified command extraction, automatic silence
submission, overlapping capture, microphone permission/cancellation, background
shutdown, self-speech suppression, PCM/WAV encoding, and AudioWorklet framing.
The running HTTPS pipeline was also checked with synthetic speech through local
wake detection, transcription, Claude, and playable reply audio. Physical iPhone
permissions, microphone routing, and recognition at desk distance remain owner
checks.
