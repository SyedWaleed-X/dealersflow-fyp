"""Run, test and smoke-check any week folder.

Every week_NN/<member>/ and week_NN/integrated/ folder has a 3-line
run_project.py that calls main(__file__). What gets started is decided by
what the folder contains, so the launcher never needs editing per week:

    backend/main.py      -> FastAPI app on :8000 (next free port if busy)
    frontend/app/        -> Next.js dev server on :3000, pointed at the API
    tests/               -> pytest
    scripts/smoke.py     -> extra end-to-end checks, run with API_URL / WEB_URL set

Commands:
    run_project.py              start everything, print URLs, Ctrl+C stops it all
    run_project.py test         pytest + typecheck + smoke (what RUN_TESTS.bat does)
    run_project.py test --fast  pytest + typecheck only
    run_project.py smoke        boot headless, check every endpoint/page, shut down
"""

from __future__ import annotations

import argparse
import collections
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

from . import database
from .jobs import kill_children_on_exit

ROOT = Path(__file__).resolve().parents[2]
NEXT_BIN = ROOT / "node_modules" / "next" / "dist" / "bin" / "next"
TSC_BIN = ROOT / "node_modules" / "typescript" / "bin" / "tsc"
API_PORT, WEB_PORT = 8000, 3000


def say(msg: str) -> None:
    print(f"[devkit] {msg}", flush=True)


def child_env(**extra: str) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
        # one model cache for every week folder (Whisper, EmbeddingGemma, torch hub)
        HF_HOME=str(ROOT / ".models" / "hf"),
        TORCH_HOME=str(ROOT / ".models" / "torch"),
        NEXT_TELEMETRY_DISABLED="1",
    )
    env.update(extra)
    return env


def port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def free_port(start: int) -> int:
    port = start
    while port_in_use(port):
        port += 1
    return port


def http_status(url: str, timeout: float = 3.0) -> int | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return None


@dataclass(frozen=True)
class Folder:
    path: Path

    @property
    def label(self) -> str:
        return f"{self.path.parent.name}/{self.path.name}"

    @property
    def has_api(self) -> bool:
        return (self.path / "backend" / "main.py").is_file()

    @property
    def has_web(self) -> bool:
        return (self.path / "frontend" / "app").is_dir()

    @property
    def has_tests(self) -> bool:
        return (self.path / "tests").is_dir()

    @property
    def smoke_script(self) -> Path | None:
        p = self.path / "scripts" / "smoke.py"
        return p if p.is_file() else None


@dataclass
class Service:
    name: str
    cmd: list[str]
    ready_url: str
    cwd: Path
    env: dict[str, str]
    echo: bool
    proc: subprocess.Popen | None = None
    log: collections.deque = field(default_factory=lambda: collections.deque(maxlen=300))
    restarts: int = 0

    def start(self) -> None:
        self.proc = subprocess.Popen(
            self.cmd,
            cwd=self.cwd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
        threading.Thread(target=self._pump, args=(self.proc,), daemon=True).start()

    def _pump(self, proc: subprocess.Popen) -> None:
        # Must keep reading: a full pipe buffer would freeze the child.
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip()
            self.log.append(line)
            if self.echo:
                print(f"[{self.name}] {line}", flush=True)

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def wait_ready(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.alive:
                return False
            status = http_status(self.ready_url)
            if status is not None and status < 500:
                return True
            time.sleep(0.5)
        return False

    def stop(self) -> None:
        if not self.alive:
            return
        if os.name == "nt":  # /T takes the whole tree (uvicorn reloader, next workers)
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                capture_output=True,
                check=False,
            )
        else:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def dump_log(self, lines: int = 40) -> None:
        print(f"----- last {lines} lines from [{self.name}] -----")
        for line in list(self.log)[-lines:]:
            print(f"  {line}")


class Stack:
    """The API and/or web services of one folder."""

    def __init__(self, folder: Folder, *, echo: bool, reload: bool, next_dist: str = ".next"):
        self.folder = folder
        self.next_dist = next_dist
        self.services: list[Service] = []
        self.api_url: str | None = None
        self.web_url: str | None = None
        self.echo = echo
        self.reload = reload

    def boot(self) -> bool:
        f = self.folder
        if f.has_api:
            port = free_port(API_PORT)
            self.api_url = f"http://127.0.0.1:{port}"
            cmd = [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]
            if self.reload:
                cmd += ["--reload", "--reload-dir", "backend"]
            api = Service("api", cmd, f"{self.api_url}/health", f.path, child_env(), self.echo)
            if not self._start(api, timeout=90):
                return False
        if f.has_web:
            if not NEXT_BIN.exists():
                say(f"next not found at {NEXT_BIN} - run `npm install` in the repo root")
                return False
            port = free_port(WEB_PORT)
            self.web_url = f"http://localhost:{port}"
            env = child_env(NEXT_PUBLIC_API_URL=self.api_url or "", DF_NEXT_DIST_DIR=self.next_dist)
            cmd = ["node", str(NEXT_BIN), "dev", "frontend", "--port", str(port)]
            web = Service("web", cmd, self.web_url, f.path, env, self.echo)
            if not self._start(web, timeout=150):
                return False
        return True

    def _start(self, svc: Service, timeout: float) -> bool:
        say(f"starting {svc.name} ...")
        svc.start()
        self.services.append(svc)
        t0 = time.monotonic()
        if svc.wait_ready(timeout):
            say(f"{svc.name} ready in {time.monotonic() - t0:.1f}s -> {svc.ready_url}")
            return True
        say(f"{svc.name} did not come up")
        if any("Another next dev server is already running" in line for line in svc.log):
            say("this folder's dashboard is already running in another window (RUN_ME?).")
            say("close that window, or just use the URL it printed.")
        svc.dump_log()
        return False

    def watchdog(self) -> None:
        """Restart a service that exited on its own (max 3 times)."""
        for svc in self.services:
            if not svc.alive and svc.restarts < 3:
                svc.restarts += 1
                say(f"{svc.name} exited (code {svc.proc.returncode}), restart {svc.restarts}/3")
                svc.start()

    def stop_all(self) -> None:
        for svc in reversed(self.services):
            svc.stop()


# --------------------------------------------------------------------------- checks


def setup(folder: Folder, command: str) -> None:
    """Make this PC ready. All questions come first, then the long work, then one summary."""
    from . import preflight as pf

    # 1. questions (so nothing stops halfway through a long install)
    env_created = pf.ensure_env_file(ROOT)
    key = pf.gemini_key_status(ROOT)
    if command == "run" and folder.has_api:
        key = pf.ask_gemini_key(ROOT)  # only asks on PCs that can't run the big local models
    tools = (["node"] if folder.has_web else []) + (
        ["ffmpeg"] if (folder.path / "backend" / "audio").is_dir() else []
    )
    missing = pf.install_missing(tools)
    if "node" in missing:
        raise SystemExit(1)

    # 2. long work, only what changed since the last run (e.g. after a git pull)
    frontend = pf.ensure_node_modules(ROOT) if folder.has_web else "not needed"
    if frontend == "failed":
        raise SystemExit(1)
    # yours, native :5432, or the built-in one; schema applied; may offer to copy old data
    db = database.prepare(folder.path, interactive=command == "run" and pf._interactive())

    # 3. one summary of what this PC has
    gpu = pf.gpu_name()
    models = pf.ollama_models()
    rows = [
        ("python env", f"{sys.version.split()[0]}, packages in sync"),
        ("settings", ".env created from .env.example" if env_created else ".env found"),
        (
            "gemini key",
            {
                "set": "set",
                "skipped": "skipped (small local model)",
                "missing": "not set (RUN_ME asks on PCs without big local models)",
            }[key],
        ),
        (
            "frontend",
            f"node {'missing' if 'node' in missing else 'ok'}, packages {frontend}",
        )
        if folder.has_web
        else ("frontend", "not in this folder"),
        ("ffmpeg", "missing" if "ffmpeg" in missing else ("ok" if shutil.which("ffmpeg") else "-")),
        ("database", f"{db.source} ({db.url.split('@')[-1]})" if db else "not used this week"),
        ("gpu", gpu or "none: CPU models, still fully working"),
        ("ollama", ", ".join(models) if models else "not running (local LLM off)"),
    ]
    say("ready:")
    for name, value in rows:
        say(f"  {name:<11} {value}")


def browser_check(web_url: str, expect_api: bool, out_dir: Path) -> list[str]:
    """Open the page in headless Chromium. Returns a list of problems (empty = pass)."""
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ["playwright not installed - run `uv sync`"]

    problems: list[str] = []
    out_dir.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = _launch_browser(pw, PlaywrightError)
        if browser is None:
            return ["no browser - run `uv run playwright install chromium` once"]
        page = browser.new_page(viewport={"width": 1366, "height": 860})
        page.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text}"))
        page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
        page.goto(web_url, wait_until="networkidle", timeout=90_000)
        if page.locator("[data-app='dealersflow']").count() == 0:
            problems.append("app shell marker [data-app='dealersflow'] not found")
        if expect_api:
            try:
                page.wait_for_selector("[data-api-status='online']", timeout=20_000)
            except PlaywrightError:
                problems.append("frontend never showed the API as online")
        page.screenshot(path=str(out_dir / "smoke-desktop.png"), full_page=True)

        # phone width: nothing may overflow sideways
        page.set_viewport_size({"width": 375, "height": 812})
        page.wait_for_timeout(300)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 0:
            problems.append(f"page scrolls sideways by {overflow}px at 375px width")
        page.screenshot(path=str(out_dir / "smoke-phone.png"), full_page=True)
        say(f"  screenshots: {out_dir / 'smoke-desktop.png'} + smoke-phone.png")
        browser.close()
    return problems


def _launch_browser(pw, error_type):
    """Playwright's own Chromium if installed, else the Edge/Chrome already on the machine."""
    for channel in (None, "msedge", "chrome"):
        try:
            browser = pw.chromium.launch(channel=channel) if channel else pw.chromium.launch()
        except error_type:
            continue
        if channel:
            say(f"  (using installed {channel}; `playwright install chromium` for the bundled one)")
        return browser
    return None


def smoke(folder: Folder) -> bool:
    ok = True
    if not (folder.has_api or folder.has_web or folder.smoke_script):
        return ok
    stack = Stack(folder, echo=False, reload=False, next_dist=".next-smoke")
    try:
        if not stack.boot():
            return False
        if stack.api_url:
            status = http_status(f"{stack.api_url}/health")
            say(f"  GET /health -> {status}")
            ok &= status == 200
        if stack.web_url:
            problems = browser_check(stack.web_url, bool(stack.api_url), folder.path / ".artifacts")
            for p in problems:
                say(f"  browser: {p}")
            say(f"  browser check -> {'pass' if not problems else 'FAIL'}")
            ok &= not problems
        if folder.smoke_script:
            env = child_env(
                API_URL=stack.api_url or "",
                WEB_URL=stack.web_url or "",
                PYTHONPATH=str(folder.path),
            )  # so the script can import backend
            code = subprocess.run(
                [sys.executable, str(folder.smoke_script)], cwd=folder.path, env=env, check=False
            ).returncode
            say(f"  scripts/smoke.py -> exit {code}")
            ok &= code == 0
        if not ok:
            for svc in stack.services:
                svc.dump_log(25)
        return ok
    finally:
        stack.stop_all()


# --------------------------------------------------------------------------- commands


def cmd_run(folder: Folder, open_browser: bool) -> int:
    if not (folder.has_api or folder.has_web):
        say("no backend/main.py or frontend/app here, nothing to start")
        return 0

    stack = Stack(folder, echo=True, reload=True)
    try:
        if not stack.boot():
            return 1
        print()
        say("=" * 54)
        if stack.api_url:
            say(f"API      {stack.api_url}      docs: {stack.api_url}/docs")
        if stack.web_url:
            say(f"Frontend {stack.web_url}")
        say("Ctrl+C stops everything")
        say("=" * 54)
        target = stack.web_url or f"{stack.api_url}/docs"
        if open_browser:
            webbrowser.open(target)
        while True:
            time.sleep(2)
            stack.watchdog()
    except KeyboardInterrupt:
        say("stopping ...")
        return 0
    finally:
        stack.stop_all()


def cmd_test(folder: Folder, fast: bool) -> int:
    results: list[tuple[str, str, float]] = []

    def step(name: str, fn) -> None:
        t0 = time.monotonic()
        outcome = fn()
        verdict = {True: "PASS", False: "FAIL", None: "skip"}[outcome]
        results.append((name, verdict, time.monotonic() - t0))

    def pytest_step() -> bool | None:
        if not folder.has_tests:
            return None
        return (
            subprocess.run(
                [sys.executable, "-m", "pytest"], cwd=folder.path, env=child_env(), check=False
            ).returncode
            == 0
        )

    def tsc_step() -> bool | None:
        if not folder.has_web:
            return None
        # typegen writes next-env.d.ts + route types, so a fresh clone typechecks without a dev run
        say("typechecking frontend (next typegen + tsc --noEmit)")
        gen = subprocess.run(
            ["node", str(NEXT_BIN), "typegen", "frontend"],
            cwd=folder.path,
            env=child_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if gen.returncode != 0:
            print(gen.stdout, gen.stderr)
            return False
        return (
            subprocess.run(
                ["node", str(TSC_BIN), "--noEmit", "-p", "frontend"], cwd=folder.path, check=False
            ).returncode
            == 0
        )

    step("pytest", pytest_step)
    step("typecheck", tsc_step)
    step("smoke", (lambda: None) if fast else (lambda: smoke(folder)))

    print()
    say(f"results for {folder.label}")
    for name, verdict, secs in results:
        say(f"  {verdict:<5} {name:<10} {secs:6.1f}s")
    failed = any(v == "FAIL" for _, v, _ in results)
    say("ALL GOOD" if not failed else "SOMETHING FAILED - scroll up")
    return 1 if failed else 0


def main(run_project_file: str) -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    kill_children_on_exit()
    folder = Folder(Path(run_project_file).resolve().parent)

    parser = argparse.ArgumentParser(
        prog="run_project.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", nargs="?", default="run", choices=["run", "test", "smoke"])
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    parser.add_argument("--fast", action="store_true", help="test: skip the smoke boot")
    args = parser.parse_args()

    say(f"{folder.label}  (python {sys.version.split()[0]}, root {ROOT.name})")
    setup(folder, args.command)
    if args.command == "run":
        sys.exit(cmd_run(folder, open_browser=not args.no_browser))
    if args.command == "test":
        sys.exit(cmd_test(folder, fast=args.fast))
    sys.exit(0 if smoke(folder) else 1)
