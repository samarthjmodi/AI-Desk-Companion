# Agent instructions

This repo is "Vidur", an AI desk companion. The Python project is in `desk-companion/`.

If you are running on the personal Mac, follow [`desk-companion/PERSONAL_MAC.md`](desk-companion/PERSONAL_MAC.md) step by step. It replaces the Raspberry Pi instructions in `desk-companion/README.md`, which are out of date.

[`PLAN.md`](PLAN.md) is the overall design across the work laptop, the personal Mac, and the iPhone. Read it for background. It assumes code is written on the work laptop; where it and `PERSONAL_MAC.md` differ on what to do on the personal Mac, follow `PERSONAL_MAC.md`.

## Ground rules

- Never ask for, print, log, or write `ANTHROPIC_API_KEY`. The owner types it into `desk-companion/.env` by hand.
- Never commit `.env`, `.venv/`, `certs/`, `data/`, or any `*.pem` file. Run `git status` before every commit and show what is staged.
- If a step needs a password, a browser login, a GUI click, or anything on the iPhone, stop and tell the owner exactly what to do, then wait.
- Work one phase at a time. At the end of each phase, show the "Done when" checks passing, commit, push, and wait for the owner to say go before starting the next phase.
- Run `git pull` before editing. Code may also be pushed from a second machine.
