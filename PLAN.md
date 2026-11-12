---
name: AI Desk Companion
overview: "A vibe-codeable AI desk companion under $100, using a spare personal iPhone as the whole body. Code is written in Cursor on the work laptop and pushed to a private personal GitHub repo. The personal Mac pulls it and runs the brain (Claude with Ollama fallback, local speech-to-text); the personal iPhone is the face, mic, speaker, and button. No keys or personal services ever touch the work laptop."
todos:
  - id: phase0-repo
    content: Confirm personal GitHub use is allowed on the work laptop, create a private repo, set repo-local personal git identity, push the scaffold
    status: pending
  - id: phase0-personal
    content: On the personal Mac install Homebrew, git, Python, Ollama, mkcert; clone the repo; add the Claude key to .env there only
    status: pending
  - id: phase0-phone
    content: Confirm the personal iPhone is on iOS 16+ and on the same home Wi-Fi as the personal Mac
    status: pending
  - id: phase1-dev-mode
    content: Add VIDUR_ENV=dev with a mock brain and mock transcript so the work laptop can run everything with no key
    status: pending
  - id: phase1-brain
    content: Claude brain with Ollama fallback, local faster-whisper speech-to-text, and offline voice
    status: pending
  - id: phase1-check
    content: Add scripts/check_setup.py, scripts/update.sh, and update .env.example plus requirements.txt
    status: pending
  - id: phase2-web
    content: Serve a single-page face with hold-to-talk; test on localhost on the work laptop, over HTTPS on the personal Mac
    status: pending
  - id: phase2-cert
    content: Create a local certificate with mkcert on the personal Mac and trust it on the personal iPhone once
    status: pending
  - id: phase3-personality
    content: Mood tags, matching face expressions, and a saved profile
    status: pending
  - id: phase4-kiosk
    content: Guided Access, stay-awake, optional phone stand, and a launch script
    status: pending
isProject: false
---

# AI Desk Companion "Vidur" (Work laptop for code, personal Mac + iPhone for running)

**Default stack (locked for vibe-coding):** you write code in Cursor on the work laptop and push it to a private repo on your personal GitHub account. Your personal Mac pulls that repo and runs the Python brain. Your personal iPhone, sitting on a charger, is the whole body: screen, microphone, speaker, and the push-to-talk button. The phone opens one web page served by the personal Mac.

**Services:** Claude (your Anthropic key) answers. Ollama on the personal Mac answers when Claude is unreachable or out of credit. `faster-whisper` on the personal Mac turns voice into text. `edge-tts` makes the voice. On the work laptop, a built-in dev mode fakes all of that so you can build without any key or account.

## Where things run

```mermaid
flowchart LR
  subgraph work [Work_Laptop]
    cursor[Cursor_Editor]
    devmode["Dev_mode (mock brain)"]
  end
  subgraph cloud [GitHub]
    repo[Private_Repo]
  end
  subgraph home [Home_WiFi]
    personalMac[Personal_Mac]
    phone[Personal_iPhone]
  end
  cursor -->|git_push| repo
  repo -->|git_pull| personalMac
  personalMac -->|Claude_API| claude[Anthropic]
  personalMac --> ollama[Ollama]
  phone -->|"HTTPS on 8443"| personalMac
```

- **Work laptop:** the Cursor editor, git, Python, the project venv. It never holds the Claude key, the `.env`, the mkcert certificate, or Ollama models, and the phone never connects to it.
- **GitHub:** a private repo on your personal account. Code only. `.env`, `certs/`, `data/`, and `.venv/` are gitignored.
- **Personal Mac:** `git pull`, the `.env` with the Claude key, Ollama, the `faster-whisper` model, the mkcert certificate, and the running server. No Cursor needed here.
- **Personal iPhone:** Safari, pointed at the personal Mac. Nothing installed.

## Hardware you need

### Required (about $0)

- **Personal iPhone on iOS 16 or newer.** Safari's media recorder and the screen wake lock both need iOS 16. Check in Settings, General, About.
- **Personal Mac** on your home Wi-Fi. It runs speech-to-text, calls Claude, and generates the voice.
- **The charging cable you already have** for the phone, left plugged in on the desk.
- **The work laptop** you already have, for writing code only.

### Optional, still under $100

- **Phone stand** — about $8 to $15. A mug is fine for the first weekend.

## Software you need

- **Work laptop:** Cursor, git, Python 3.11+, the project venv. A login to your personal GitHub account, scoped to this repo.
- **Personal Mac:** [Homebrew](https://brew.sh), git, Python 3.11+, [Ollama](https://ollama.com) with `llama3.2`, [mkcert](https://github.com/FiloSottile/mkcert), and the [GitHub CLI](https://cli.github.com) (`brew install gh`) to clone the private repo.
- **Personal iPhone:** Safari only.
- **Accounts:** your personal GitHub account and your Anthropic key with $5 of credit. Set a monthly spend limit in the [Anthropic Console](https://console.anthropic.com) under Settings, Limits.
- **Python libraries:** `anthropic`, `faster-whisper`, `fastapi`, `uvicorn`, `python-multipart`, `openai` (only as the client for Ollama's OpenAI-compatible endpoint), `edge-tts`, `soundfile`, `numpy`, `PyYAML`, `python-dotenv`.

## How a conversation works

1. On the personal Mac, `scripts/run.sh` starts the server on port 8443. On the iPhone you open `https://<personal-mac-name>.local:8443` and tap the face once to allow the mic and start audio.
2. You hold the big button. The page records with `MediaRecorder` (Safari produces `audio/mp4`, which `faster-whisper` decodes directly) and the face switches to listening at once.
3. You release. The page posts the clip to `/api/talk` and shows the thinking face.
4. The personal Mac transcribes locally, asks Claude, synthesizes an mp3, and returns `{ reply, mood, audio_url }`.
5. The phone swaps to that mood and plays the mp3.

**Brain routing:** `LLM_PROVIDER=hybrid` calls Claude first using `CLAUDE_MODEL` (default: the current Claude Haiku model). It falls back to Ollama on a missing key, an error (including running out of credit), or more than 8 seconds. The system prompt goes in Claude's separate `system` field.

**Dev mode (work laptop):** `VIDUR_ENV=dev` swaps in a mock brain that returns canned replies with rotating moods, a mock transcript instead of `faster-whisper`, and macOS `say` for the voice. No key, no model download, no outside service. The page works at `http://localhost:8443` in the work laptop's browser, because browsers allow the mic on localhost without a certificate.

**Memory:** the last 12 turns in RAM, plus `data/profile.json` on the personal Mac for facts such as your name.

**Credit math:** each exchange on Haiku costs a fraction of a cent, so $5 covers on the order of a couple thousand exchanges. Check current prices on Anthropic's pricing page; when credit runs out, Vidur keeps working through Ollama.

## Build steps

### Phase 0: Set up the three devices (1 evening)

**On the work laptop**

1. Check that pushing to a personal GitHub account from the work laptop is allowed under company policy. If it is not, do the whole build on the personal Mac instead, using Cursor there; nothing else in this plan changes.
2. Delete any `.env` you already created in [desk-companion](desk-companion) on the work laptop, so the Claude key never lives there.
3. On github.com, signed in as your personal account, create a **private** repo named `AI-Desk-Companion` with no README.
4. Set a personal identity for this repo only, so work settings are untouched:

```bash
cd "/Users/smodi/Desktop/Physical AI"
git config user.name "Your Name"
git config user.email "you@personal-email.com"
```

5. Push the existing scaffold. Use HTTPS with a fine-grained personal access token scoped to only this repo, so the work laptop never holds a token for the rest of your account:

```bash
git add desk-companion
git commit -m "Desk companion scaffold"
git branch -M main
git remote add origin https://github.com/<your-username>/AI-Desk-Companion.git
git push -u origin main
```

   When git asks for a password, paste the token. Confirm on github.com that `.env` and `.venv` are not in the repo.

**On the personal Mac**

6. Install the tools:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install git python@3.12 gh mkcert
brew install --cask ollama
ollama pull llama3.2
```

7. Clone the repo and set it up:

```bash
gh auth login
gh repo clone <your-username>/AI-Desk-Companion ~/AI-Desk-Companion
cd ~/AI-Desk-Companion/desk-companion
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
open -e .env
```

   Add `ANTHROPIC_API_KEY=sk-ant-...` to that `.env` and save. This is the only place the key lives.

8. Set the monthly spend limit in the Anthropic Console.
9. Note the personal Mac's network name from System Settings, General, Sharing (it looks like `Your-MacBook.local`).

**On the personal iPhone**

10. Update to iOS 16 or newer, join the same home Wi-Fi as the personal Mac (not a guest network), and plug it into power.

### Phase 1: The brain (1 to 2 evenings, coded on the work laptop)

1. Add `VIDUR_ENV` to [desk-companion/companion/config.py](desk-companion/companion/config.py). `dev` forces the mock brain, mock transcript, and `say` voice; `prod` uses the real services.
2. Fix startup in [desk-companion/companion/main.py](desk-companion/companion/main.py). `SpeechToText` and `Brain` currently require `OPENAI_API_KEY` and crash without it.
3. Add `companion/providers.py`: a mock provider for dev, Claude through the `anthropic` SDK, and Ollama through its OpenAI-compatible endpoint. Claude times out at 8 seconds and falls back to Ollama. Every reply reports which provider answered.
4. Update [desk-companion/companion/llm.py](desk-companion/companion/llm.py) to use the router.
5. Replace the Whisper API call in [desk-companion/companion/stt.py](desk-companion/companion/stt.py) with `faster-whisper` (`base.en`, `int8` on CPU), plus the mock transcript for dev.
6. Add the macOS `say` fallback in [desk-companion/companion/tts.py](desk-companion/companion/tts.py).
7. Update [desk-companion/.env.example](desk-companion/.env.example) with `VIDUR_ENV=dev`, `LLM_PROVIDER=hybrid`, `ANTHROPIC_API_KEY=`, `CLAUDE_MODEL`, `LLM_TIMEOUT_S=8`, `WHISPER_MODEL=base.en`, and the Ollama settings. Remove the OpenAI key lines. Update [desk-companion/requirements.txt](desk-companion/requirements.txt).
8. Add `scripts/check_setup.py` (on the personal Mac: records two seconds, transcribes, pings Claude and Ollama, plays a voice line) and `scripts/update.sh` (`git pull`, `pip install -r requirements.txt`, restart the server).
9. Add `certs/` and `data/` to [desk-companion/.gitignore](desk-companion/.gitignore), which already covers `.env` and `.venv/`.
10. Commit and push.

**Done when:** on the work laptop, `VIDUR_ENV=dev python -m companion.say "hello"` speaks a canned reply with no key. On the personal Mac, after `scripts/update.sh`, the same command with `VIDUR_ENV=prod` speaks a Claude reply, and still answers through Ollama after you blank out the key.

### Phase 2: The phone becomes the face (1 to 2 evenings)

1. Add `companion/web.py` with FastAPI. One route serves the page, `POST /api/talk` accepts the audio upload, and `/static/reply.mp3` is the latest reply.
2. Add `web/index.html`, one file, no build step: a big CSS face, a full-width hold button, and the moods idle, listening, thinking, talking. Touch events, not click events, so holding works on iOS. Mouse events too, so it works in the work laptop's browser.
3. Record with `MediaRecorder` using the first supported type among `audio/mp4` and `audio/webm`. Post on release, play the returned mp3, and call `navigator.wakeLock.request("screen")` after the first tap.
4. `scripts/run.sh` serves plain HTTP on localhost when `VIDUR_ENV=dev` and HTTPS on the network when `VIDUR_ENV=prod`.
5. On the work laptop, open `http://localhost:8443`, hold the button, and confirm the face and mock replies. Commit and push.
6. HTTPS, once, on the personal Mac:
   - `mkcert -install`, then, inside `desk-companion/certs`, `mkcert <personal-mac-name>.local localhost $(ipconfig getifaddr en0)`.
   - AirDrop the `rootCA.pem` from `mkcert -CAROOT` to the iPhone, install the profile, then enable it under Settings, General, About, Certificate Trust Settings.
7. On the personal Mac, run `scripts/update.sh` and then `scripts/run.sh`. On the iPhone, open `https://<personal-mac-name>.local:8443`, allow the mic, and talk.

**Done when:** you hold the button on the iPhone, speak, and Claude's reply comes out of the phone's speaker while the face changes.

### Phase 3: Personality (1 evening)

1. Ask the model, in [desk-companion/configs/default.yaml](desk-companion/configs/default.yaml), to start every reply with one tag: `[happy]`, `[curious]`, `[sleepy]`, `[surprised]`, or `[sad]`. Strip the tag before speaking and return it as `mood`. The mock brain cycles through the same tags so you can build the faces on the work laptop.
2. Give each mood its own eyes and mouth in `web/index.html`. A small dot in the corner means Ollama answered instead of Claude.
3. Add `companion/profile.py`. A `[remember: ...]` tag saves a fact to `data/profile.json`, which is gitignored and only exists on the personal Mac.
4. Cap replies at 1 to 3 sentences and `max_tokens` around 200.

**Done when:** the face matches the tone of the reply, and it still knows your name after you restart the server on the personal Mac.

### Phase 4: Make it live on the desk (1 evening)

1. On the iPhone, turn on Guided Access (Settings, Accessibility, Guided Access). Open the page, triple-click the side button, and the phone is locked to Vidur until you triple-click again.
2. Set Auto-Lock to Never while testing. The wake lock covers the kiosk case after that.
3. On the personal Mac, add a launch agent (`deploy/com.vidur.server.plist`) so `scripts/run.sh` starts at login and restarts if it crashes.
4. Put the phone on a stand, on the charger, at the front of the desk.

**Done when:** you open the personal Mac, the server is already running, you hold the button on the phone, and it answers.

## Daily loop

1. Work laptop: edit in Cursor, try it in dev mode at `http://localhost:8443`, commit, `git push`.
2. Personal Mac: `scripts/update.sh`.
3. Personal iPhone: pull down to refresh the page and talk.

## Project layout

```
AI-Desk-Companion/                 # private personal GitHub repo
  desk-companion/
    companion/
      main.py                # CLI loop, still useful without the phone
      say.py                 # one-shot text test
      web.py                 # FastAPI page + /api/talk
      config.py              # VIDUR_ENV=dev or prod
      providers.py           # mock, Claude, Ollama
      llm.py                 # chat, memory, mood tags
      stt.py                 # faster-whisper or mock transcript
      tts.py                 # edge-tts, macOS say fallback
      memory.py
      profile.py             # data/profile.json
    web/index.html           # the face, button, and recorder
    configs/default.yaml
    scripts/check_setup.py
    scripts/run.sh
    scripts/update.sh
    deploy/com.vidur.server.plist
    certs/                   # gitignored, personal Mac only
    data/                    # gitignored, personal Mac only
    .env.example             # committed; .env is gitignored
    requirements.txt
```

## Success criteria

- On the work laptop, the whole app runs in dev mode with no key, no Ollama, and no outside service.
- On the iPhone, hold the button, ask something, and hear Claude's answer in about 2 to 4 seconds.
- The face changes for listening, thinking, and talking, and again to match the reply's mood.
- Remove the key or run out of credit on the personal Mac and it still answers through Ollama.
- `git grep sk-ant` on GitHub finds nothing; the key exists only in the personal Mac's `.env`.
- It remembers your name after a restart.
- Money spent on new parts is $0, or about $10 for a stand.

## Cost and gotchas

- **Hardware:** $0. A stand is the only purchase worth making.
- **Running cost:** your $5 of Claude credit. Speech-to-text, Ollama, and the voice are free.
- **Work laptop policy.** Pushing to personal GitHub from a work machine is the step most likely to be restricted. Check before Phase 0; if it is not allowed, run Cursor on the personal Mac instead.
- **Keep identities separate.** Repo-local `git config` keeps your personal email off work repos and your work email off this one. A fine-grained token scoped to one repo limits what the work laptop can reach.
- **Never commit secrets.** `.env`, `certs/`, and `data/` are gitignored. Check `git status` before each push.
- **The certificate is the sharp edge.** If the mic prompt never appears on the iPhone, the page is not trusted HTTPS. Reinstall the mkcert root and enable full trust.
- **Same Wi-Fi.** The iPhone and the personal Mac must be on the same home network, not a guest network.
- **First tap matters.** iOS will not play audio or keep the screen awake until you touch the page once after loading it.
