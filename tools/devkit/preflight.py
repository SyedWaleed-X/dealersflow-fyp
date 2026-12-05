"""Get any PC ready before anything starts: questions first, long work after, then a summary.

Runs on every RUN_ME / RUN_TESTS and costs about 0 s once everything is there (for example on a
laptop after `git pull`: only what changed is redone). Python packages are handled one level up
(tools/py.bat -> uv sync, before this runs). This covers the rest:
  * `.env`: created from `.env.example` on the first run.
  * Gemini key: RUN_ME asks once when this PC can't run the big local models (no NVIDIA GPU, or
    Ollama not running), checks the key with Google, saves it to `.env`, never prints it.
    Enter skips; RUN_ME won't ask again (delete the DF_GEMINI_SKIPPED line to be asked again).
  * Node.js / FFmpeg missing: one question for both, winget installs them, PATH is refreshed so
    the run carries on in the same window (no "close and run again").
  * node_modules: `npm ci` only when package-lock.json changed since the last install.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

WINGET_IDS = {"node": "OpenJS.NodeJS.LTS", "ffmpeg": "Gyan.FFmpeg"}
TOOL_NAMES = {"node": "Node.js", "ffmpeg": "FFmpeg"}
# for PCs without winget (older or trimmed-down Windows): the official download pages
DOWNLOAD_PAGES = {
    "node": "https://nodejs.org/en/download",
    "ffmpeg": "https://ffmpeg.org/download.html",
}
STAMP = ".df-lock-sha256"
KEY = "DF_GEMINI_API_KEY"
SKIPPED = "DF_GEMINI_SKIPPED"
KEY_PAGE = "https://aistudio.google.com/apikey"
MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1"


def _say(msg: str) -> None:
    print(f"[devkit] {msg}", flush=True)


def _interactive() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()


# ---- .env ---------------------------------------------------------------------------


def ensure_env_file(root: Path) -> bool:
    """Create <root>/.env from .env.example on the first run. True if it was created."""
    env, example = root / ".env", root / ".env.example"
    if env.exists() or not example.is_file():
        return False
    env.write_bytes(example.read_bytes())
    return True


def read_env(path: Path, key: str) -> str | None:
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        k, sep, v = line.strip().partition("=")
        if sep and k.strip() == key:
            return v.strip().strip('"').strip("'")
    return None


def set_env(path: Path, key: str, value: str) -> None:
    """Replace `key=...` (commented or not) or append it; keeps every other line as it was."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    for i, line in enumerate(lines):
        if line.strip().lstrip("#").strip().partition("=")[0].strip() == key:
            lines[i] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


# ---- Gemini key ---------------------------------------------------------------------


def big_local_models_possible() -> bool:
    """Can this PC run everything locally? (NVIDIA GPU present and Ollama answering.)"""
    if not shutil.which("nvidia-smi"):
        return False
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1):
            return True
    except (urllib.error.URLError, OSError):
        return False


def check_gemini_key(key: str) -> str:
    """'ok', 'invalid' or 'unknown' (no internet). The key goes in a header, never the URL."""
    req = urllib.request.Request(MODELS_URL, headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=8):
            return "ok"
    except urllib.error.HTTPError as e:
        return "invalid" if e.code in (400, 401, 403) else "unknown"
    except (urllib.error.URLError, OSError):
        return "unknown"


def gemini_key_status(root: Path) -> str:
    """'set', 'skipped' or 'missing', from <root>/.env (or the environment)."""
    if os.environ.get(KEY) or read_env(root / ".env", KEY):
        return "set"
    return "skipped" if read_env(root / ".env", SKIPPED) else "missing"


def ask_gemini_key(root: Path, ask=getpass.getpass, check=check_gemini_key) -> str:
    """Ask once, check it with Google, save it. Returns the new status for the summary."""
    status = gemini_key_status(root)
    if status != "missing" or not _interactive() or big_local_models_possible():
        return status
    print()
    _say("This PC can't run the big local AI models, so the Gemini cloud model is used instead.")
    _say(f"Get a free key at {KEY_PAGE} (sign in, 'Create API key', copy it).")
    for _ in range(3):
        key = ask("[devkit] Paste your Gemini API key (hidden), or press Enter to skip: ").strip()
        if not key:
            set_env(root / ".env", SKIPPED, "1")
            _say("skipped: the small local model is used. Add the key to .env any time.")
            return "skipped"
        verdict = check(key)
        if verdict == "invalid":
            _say("Google says that key is not valid. Copy it again (the whole thing) and paste.")
            continue
        set_env(root / ".env", KEY, key)
        _say(
            "key saved to .env"
            + (
                " and checked with Google"
                if verdict == "ok"
                else " (couldn't reach Google to check it; it will be tried on use)"
            )
        )
        return "set"
    _say("no valid key after 3 tries: skipped for now, RUN_ME will ask again next time.")
    return "missing"


# ---- Node.js / FFmpeg ---------------------------------------------------------------


def refresh_path() -> None:
    """Pick up programs installed a moment ago (winget) without opening a new window."""
    if sys.platform != "win32":
        return
    import winreg

    found: list[str] = []
    for hive, sub in (
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, sub) as k:
                found += os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]).split(";")
        except OSError:
            continue
    found.append(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"))
    current = os.environ.get("PATH", "").split(os.pathsep)
    new = [p for p in found if p and p not in current]
    os.environ["PATH"] = os.pathsep.join(current + new)


def install_missing(tools: list[str]) -> list[str]:
    """Ask once for all missing tools, install them with winget, carry on. Returns the rest."""
    missing = [t for t in tools if not shutil.which(t)]
    if not missing:
        return []
    names = " and ".join(TOOL_NAMES[t] for t in missing)
    if not (_interactive() and shutil.which("winget")):
        for t in missing:
            how = (
                f"winget install -e --id {WINGET_IDS[t]}"
                if shutil.which("winget")
                else f"download it from {DOWNLOAD_PAGES[t]}"
            )
            _say(f"{TOOL_NAMES[t]} is missing: {how}, then run again")
        return missing
    answer = input(f"[devkit] {names} not installed. Install now with winget? [Y/n] ")
    if answer.strip().lower() not in ("", "y", "yes"):
        return missing
    for t in missing:
        _say(f"installing {TOOL_NAMES[t]} ...")
        subprocess.run(
            [
                "winget",
                "install",
                "-e",
                "--id",
                WINGET_IDS[t],
                "--accept-package-agreements",
                "--accept-source-agreements",
            ],
            check=False,
        )
    refresh_path()
    still = [t for t in missing if not shutil.which(t)]
    for t in still:
        _say(
            f"{TOOL_NAMES[t]} installed but this window can't see it yet: double-click RUN_ME again"
        )
    return still


# ---- frontend packages --------------------------------------------------------------


def ensure_node_modules(root: Path) -> str:
    """'unchanged', 'installed' or 'failed'. Reinstalls only when package-lock.json changed."""
    lock = root / "package-lock.json"
    modules = root / "node_modules"
    stamp = modules / STAMP
    want = hashlib.sha256(lock.read_bytes()).hexdigest()
    if stamp.is_file() and stamp.read_text().strip() == want:
        return "unchanged"
    npm_finished = (modules / ".package-lock.json").is_file()  # npm writes this after an install
    if not stamp.exists() and npm_finished and (modules / "next").is_dir():
        stamp.write_text(want)  # trust an install that predates stamps, once
        return "unchanged"

    npm = shutil.which("npm")
    if npm is None:
        _say("npm not found: install Node.js 20.9+ and run again")
        return "failed"
    _say("installing frontend packages (npm ci): a few minutes the first time ...")
    if subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=root, check=False).returncode:
        _say("npm ci failed: scroll up for the reason")
        return "failed"
    stamp.write_text(want)
    return "installed"


# ---- summary ------------------------------------------------------------------------


def gpu_name() -> str | None:
    if not shutil.which("nvidia-smi"):
        return None
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        out.stdout.strip().splitlines()[0] if out.returncode == 0 and out.stdout.strip() else None
    )


def ollama_models() -> list[str] | None:
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1) as r:
            return [m.get("name", "") for m in json.load(r).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return None
