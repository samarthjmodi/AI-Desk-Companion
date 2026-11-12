#!/usr/bin/env python3
"""Install Vidur for the current macOS login account, without sudo."""
from __future__ import annotations

import os
import plistlib
import signal
import subprocess
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
LABEL = "com.vidur.server"


def agent_configuration(project: Path, home: Path) -> dict:
    template = (project / "deploy" / f"{LABEL}.plist").read_bytes()
    configuration = plistlib.loads(template)

    def expand(value):
        if isinstance(value, str):
            return value.replace("__PROJECT_DIR__", str(project)).replace("__HOME_DIR__", str(home))
        if isinstance(value, list):
            return [expand(item) for item in value]
        if isinstance(value, dict):
            return {key: expand(item) for key, item in value.items()}
        return value

    return expand(configuration)


def stop_manual_server(project: Path) -> None:
    pid_file = project / "data" / "server.pid"
    if not pid_file.exists():
        return
    pid = int(pid_file.read_text().strip())
    process = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    if process.returncode:
        pid_file.unlink(missing_ok=True)
        return
    if "scripts/run.sh" not in process.stdout:
        raise RuntimeError("The PID file does not identify a Vidur launcher; no process was stopped")
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.25)
    raise RuntimeError("The previous Vidur server is still stopping; retry in a moment")


def main() -> None:
    if sys.platform != "darwin":
        raise SystemExit("This installer is for macOS.")
    home = Path.home()
    target = home / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    service = f"gui/{os.getuid()}/{LABEL}"
    configuration = agent_configuration(PROJECT_DIR, home)
    if not (PROJECT_DIR / ".venv" / "bin" / "python").is_file():
        raise SystemExit("Set up the project Python environment first.")
    certs = [p for p in (PROJECT_DIR / "certs").glob("*.pem") if not p.name.endswith("-key.pem") and p.name != "rootCA.pem"]
    if len(certs) != 1 or not certs[0].with_name(certs[0].stem + "-key.pem").is_file():
        raise SystemExit("Generate the HTTPS certificate and matching key before installing the agent.")
    loaded = subprocess.run(["launchctl", "print", service], capture_output=True).returncode == 0
    if loaded:
        subprocess.run(["launchctl", "bootout", service], check=True)
    stop_manual_server(PROJECT_DIR)
    target.parent.mkdir(parents=True, exist_ok=True)
    (home / "Library" / "Logs").mkdir(parents=True, exist_ok=True)
    with target.open("wb") as file:
        plistlib.dump(configuration, file)
    target.chmod(0o644)
    subprocess.run(["/usr/bin/plutil", "-lint", str(target)], check=True)
    subprocess.run(["launchctl", "enable", service], check=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(target)], check=True)
    print("Vidur is registered to start at login and restart automatically.")
    print(f"Log file: {home / 'Library' / 'Logs' / 'vidur.log'}")


if __name__ == "__main__":
    main()
