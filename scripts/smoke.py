"""End-to-end check against the REAL running servers (the launcher sets API_URL / WEB_URL).

    uv run python run_project.py smoke      boots everything, runs this, shuts down

Checks: health + config, GPU probe answers, a spoken voice note (Windows TTS -> .m4a) and a
WhatsApp-style .ogg go through upload -> 16 kHz mono WAV, bad uploads are refused, and a
workflow run pauses for review, pauses for approval, and only then releases. The /design
style guide renders with no console errors and no sideways scroll at 375 px. /intake records
a fake microphone, uploads it, and explains a refused permission.
"""

import os
import sys
import tempfile
import time
import wave
from pathlib import Path

import httpx

from backend.audio.synth import make_speech, make_tone

API = os.environ["API_URL"]
WEB = os.environ.get("WEB_URL", "")
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    """Record one named check and print it."""
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""), flush=True)
    if not ok:
        failures.append(name)


def main() -> int:
    """Run every live check against API_URL / WEB_URL."""
    c = httpx.Client(base_url=API, timeout=120)
    print(f"smoke against {API}")

    check("GET /health", c.get("/health").json().get("status") == "ok")
    cfg = c.get("/api/system/config").json()
    check("config hides secrets", "gemini_api_key" not in cfg, f"mode={cfg['model_mode']}")
    db = c.get("/api/system/database").json()
    # no PostgreSQL on a teammate's laptop is fine, the endpoint must still answer honestly
    check(
        "database status answers",
        "reachable" in db,
        f"PostgreSQL {db.get('server_version')}, pgvector {db.get('pgvector')}, "
        f"schema v{db.get('schema_version')}"
        if db.get("reachable")
        else db.get("error", "")[:120],
    )
    deps = c.get("/api/system/dependencies").json()
    check("ffmpeg visible to the API", deps["ffmpeg"] is True)

    t0 = time.monotonic()
    gpu = c.get("/api/system/gpu").json()
    check(
        "GPU probe answers",
        "ready_for_training" in gpu,
        f"{gpu.get('device_name') or gpu.get('note')}, training ready="
        f"{gpu.get('ready_for_training')}, {time.monotonic() - t0:.1f}s",
    )

    with tempfile.TemporaryDirectory() as tmp:
        notes = [make_tone(Path(tmp) / "whatsapp.ogg", seconds=2.0)]
        speech = make_speech(
            Path(tmp) / "iphone.m4a", "DHA phase six mein das marla ghar chahiye, budget teen crore"
        )
        if speech:
            notes.append(speech)
        for note in notes:
            r = c.post("/api/audio/normalize", files={"file": (note.name, note.read_bytes())})
            if r.status_code != 200:
                check(f"upload {note.name}", False, r.text[:200])
                continue
            body = r.json()
            wav_path = Path(tmp) / f"{body['id']}.wav"
            wav_path.write_bytes(c.get(body["wav_url"]).content)
            with wave.open(str(wav_path)) as w:
                fmt = (w.getframerate(), w.getnchannels(), w.getsampwidth())
            check(
                f"upload {note.name} -> 16k mono wav",
                fmt == (16_000, 1, 2),
                f"{body['source']['codec']} {body['source']['sample_rate']}Hz/"
                f"{body['source']['channels']}ch -> {fmt}, {body['duration_s']}s",
            )

    r = c.post("/api/audio/normalize", files={"file": ("evil.exe", b"MZ")})
    check("refuses .exe upload", r.status_code == 415)
    r = c.post("/api/audio/normalize", files={"file": ("fake.ogg", b"hello")})
    check("refuses non-audio .ogg", r.status_code == 422)

    thread = f"smoke-{int(time.time())}"
    s = c.post("/api/workflow/runs", json={"thread_id": thread, "raw_text": "plot chahiye"}).json()
    check("workflow pauses for review", s["stage"] == "needs_review")
    lead = {
        "intent": "buy",
        "property_type": "plot",
        "city": "Lahore",
        "society": "Lake City",
        "price_pkr": 18_000_000,
        "area_marla": 10,
        "phone": "03331234567",
    }
    s = c.post(f"/api/workflow/runs/{thread}/resume", json={"lead": lead}).json()
    check(
        "then pauses for approval",
        s["stage"] == "awaiting_approval" and "release" not in s["history"],
    )
    s = c.post(f"/api/workflow/runs/{thread}/resume", json={"approved": True}).json()
    released = s["stage"] == "approved" and s["history"][-1] == "release"
    check("released only after approval", released, " -> ".join(s["history"]))

    if WEB:
        check_design_page()
        check_recorder_page()

    print(f"smoke: {'all passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


def launch(pw, args: list[str] | None = None):
    """Playwright's Chromium, else the installed Edge, else Chrome (same order as the launcher)."""
    from playwright.sync_api import Error as PlaywrightError

    for channel in (None, "msedge", "chrome"):
        try:
            return pw.chromium.launch(channel=channel, args=args or [])
        except PlaywrightError:
            continue
    return None


def check_recorder_page() -> None:
    """Record 2 s from a fake microphone at phone width, play it back, send it to the API and
    get a 16 kHz WAV id back. Then a refused permission must show the right message."""
    from playwright.sync_api import sync_playwright

    fake_mic = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
    with sync_playwright() as pw:
        browser = launch(pw, fake_mic)
        if browser is None:
            check("/intake recorder", False, "no Chromium, Edge or Chrome for Playwright")
            return
        phone = {"width": 375, "height": 812}
        ctx = browser.new_context(viewport=phone, permissions=["microphone"])
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{WEB}/intake", wait_until="networkidle", timeout=90_000)
        page.get_by_role("button", name="Record").click()
        page.wait_for_selector("[data-phase=recording]", timeout=10_000)
        page.wait_for_timeout(2200)
        drew = page.evaluate(
            "() => { const c = document.querySelector('[data-testid=visualiser]');"
            " if (!c) return false;"
            " const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;"
            " return d.some((v, i) => i % 4 === 3 && v > 0); }"
        )
        page.get_by_role("button", name="Stop").click()
        page.wait_for_selector("[data-testid=playback]", timeout=10_000)
        page.get_by_role("button", name="Send to the API").click()
        page.wait_for_selector("[data-testid=recorder-sent]", timeout=60_000)
        status = page.get_by_test_id("recorder-status").inner_text()
        note_id = page.get_by_test_id("recorder-sent").inner_text().strip()
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        ctx.close()
        # leave nothing behind: the test beep must not sit in the dealer's notes list
        cleaned = httpx.delete(f"{API}/api/notes/{note_id}", timeout=10).status_code

        # permission refused: the browser's own error, shown as our plain message
        ctx = browser.new_context(viewport=phone)
        ctx.add_init_script(
            "navigator.mediaDevices.getUserMedia = () =>"
            " Promise.reject(new DOMException('denied by test', 'NotAllowedError'));"
        )
        page = ctx.new_page()
        page.goto(f"{WEB}/intake", wait_until="networkidle", timeout=90_000)
        page.get_by_role("button", name="Record").click()
        page.wait_for_selector("[data-testid=recorder-problem]", timeout=10_000)
        problem = page.get_by_test_id("recorder-problem").get_attribute("data-problem")
        browser.close()
    check("/intake records a fake mic and the API converts it", "Received" in status, status)
    check("/intake visualiser draws while recording", drew is True)
    check("/intake test note deleted afterwards", cleaned == 204, f"{note_id}: HTTP {cleaned}")
    check("/intake has no page errors", not errors, "; ".join(errors)[:200])
    check("/intake fits 375 px", overflow <= 0, f"overflow {overflow}px")
    check("/intake explains a refused microphone", problem == "denied", str(problem))


def check_design_page() -> None:
    """The style guide is a real page: render it like a phone and look for problems."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = launch(pw)
        if browser is None:
            check("/design renders", False, "no Chromium, Edge or Chrome for Playwright")
            return
        page = browser.new_page(viewport={"width": 375, "height": 812})
        errors: list[str] = []
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        resp = page.goto(f"{WEB}/design", wait_until="networkidle", timeout=90_000)
        heading = page.get_by_role("heading", name="Design system").count()
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        browser.close()
    check(
        "/design renders",
        resp is not None and resp.ok and heading == 1,
        f"HTTP {resp and resp.status}",
    )
    check("/design has no console errors", not errors, "; ".join(errors)[:200])
    check("/design fits 375 px", overflow <= 0, f"overflow {overflow}px")


if __name__ == "__main__":
    sys.exit(main())
