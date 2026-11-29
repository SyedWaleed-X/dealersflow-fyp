"""Get a fresh PC ready before anything starts. Runs on every RUN_ME / RUN_TESTS, costs ~0 s
once everything is there.

Python packages are handled one level up (tools/py.bat -> uv). This covers the rest:
  * node_modules: `npm ci` when missing or when package-lock.json changed since the last install
  * Node.js / FFmpeg missing: offer a winget install (only when someone is at the keyboard)
"""

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

WINGET_IDS = {"node": "OpenJS.NodeJS.LTS", "ffmpeg": "Gyan.FFmpeg"}
STAMP = ".df-lock-sha256"


def _say(msg: str) -> None:
    print(f"[devkit] {msg}", flush=True)


def _interactive() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()


def offer_install(tool: str) -> None:
    """Offer to install a missing tool. Exits after installing (PATH needs a new window)."""
    if shutil.which(tool):
        return
    package = WINGET_IDS[tool]
    if not (_interactive() and shutil.which("winget")):
        _say(f"{tool} is missing - install it (winget install -e --id {package}) and run again")
        return
    answer = input(f"[devkit] {tool} is not installed. Install it now with winget? [Y/n] ")
    if answer.strip().lower() not in ("", "y", "yes"):
        return
    subprocess.run(
        [
            "winget",
            "install",
            "-e",
            "--id",
            package,
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        check=False,
    )
    _say(
        f"{tool} installed. Close this window and double-click RUN_ME again "
        "(Windows only sees new programs in a new window)."
    )
    sys.exit(0)


def ensure_node_modules(root: Path) -> bool:
    """Install the shared frontend packages once, and again only when the lockfile changes."""
    lock = root / "package-lock.json"
    modules = root / "node_modules"
    stamp = modules / STAMP
    want = hashlib.sha256(lock.read_bytes()).hexdigest()
    if stamp.is_file() and stamp.read_text().strip() == want:
        return True
    npm_finished = (modules / ".package-lock.json").is_file()  # npm writes this after an install
    if not stamp.exists() and npm_finished and (modules / "next").is_dir():
        stamp.write_text(want)  # trust an install that predates stamps, once
        return True

    npm = shutil.which("npm")
    if npm is None:
        _say("npm not found - install Node.js 20.9+ and run again")
        return False
    _say("installing frontend packages (npm ci). First time takes a few minutes ...")
    if subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=root, check=False).returncode:
        _say("npm ci failed - scroll up for the reason")
        return False
    stamp.write_text(want)
    return True
