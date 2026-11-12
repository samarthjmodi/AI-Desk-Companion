# Vidur, an AI Desk Companion

> **The current build runs on a personal Mac and iPhone, not a Raspberry Pi.** Follow [PERSONAL_MAC.md](PERSONAL_MAC.md). The Pi instructions below are out of date.

A push-to-talk desk buddy with an animated face, voice in/out, and an LLM brain.

**Stack (locked):** Python · OpenAI API *or* Ollama · `edge-tts` · pygame face · Raspberry Pi 4 + HDMI screen

Develop on your Mac first (spacebar = talk). Deploy the same app to the Pi when hardware arrives.

## Shopping list (~$130–190)

| Item | Approx | Notes |
|------|--------|-------|
| Raspberry Pi 4 (2GB or 4GB) | $45–60 | Prefer 4GB if you can |
| 32GB microSD (A2) | $8–12 | Flash Raspberry Pi OS Lite or Desktop |
| Official USB-C PSU (5V 3A) | $8–12 | Don't cheap out on power |
| 3.5" HDMI IPS screen | $25–40 | HDMI = zero driver pain with pygame |
| USB speakerphone *or* USB mic + small speaker | $20–40 | Jabra-style dongle mics work great |
| Momentary push button + jumper wires | $5–10 | GPIO push-to-talk on Pi |
| Case / stand (cardboard OK for v1) | $0–20 | Point the screen at you |
| **Total** | **~$110–190** | Leaves room for API credits |

Optional later: better mic, LEDs for “listening,” 3D-printed shell.

## Quick start (Mac)

```bash
cd desk-companion
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add OPENAI_API_KEY, or set LLM_PROVIDER=ollama
python -m companion.main
```

- Hold **space** to talk, release to send
- **Esc** quits
- Face moods: idle → listening → thinking → talking

### Ollama (free, local)

```bash
ollama pull llama3.2
# in .env:
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
```

## Pi deploy (when hardware lands)

1. Flash Raspberry Pi OS, enable SSH, connect Wi‑Fi
2. Plug in HDMI screen, USB audio, button on **GPIO 17 → GND**
3. Copy this folder to the Pi, create venv, install requirements
4. In `.env` set `PLATFORM=pi` and `PTT_GPIO=17`
5. `python -m companion.main` (or autostart via systemd — see `deploy/companion.service`)

## Project layout

```
desk-companion/
  companion/
    main.py          # loop: PTT → STT → LLM → TTS + face
    config.py
    audio_io.py      # record / play
    stt.py           # speech → text
    llm.py           # chat brain
    tts.py           # text → speech
    face.py          # pygame face + moods
    ptt.py           # spacebar (Mac) or GPIO (Pi)
    memory.py        # short rolling chat memory
  configs/default.yaml
  deploy/companion.service
  .env.example
  requirements.txt
```

## Build phases

1. **Day 1** — Run on Mac with spacebar + face + LLM text replies (TTS optional)
2. **Day 2** — Wire full voice loop; tune personality in `configs/default.yaml`
3. **Day 3–4** — Parts arrive; boot Pi, HDMI face, USB audio
4. **Day 5** — GPIO button, autostart, nicer face animations / moods from LLM

## Personality

Edit `configs/default.yaml` → `system_prompt`. Keep it short and specific (name, vibe, length of answers).
