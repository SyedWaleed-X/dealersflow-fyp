"use client";

import { AlertTriangle, CheckCircle2, Mic, RotateCcw, Square, Upload } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { buttonClass } from "@/components/ui/Button";
import { API_URL } from "@/lib/api";

// Record a voice note in the browser, watch it live, play it back, send it to the API.
// Format: whatever this browser can record (Chrome/Edge/Firefox -> WebM or Ogg Opus, Safari ->
// MP4/AAC). The API's FFmpeg step turns any of them into 16 kHz mono WAV.
const FORMATS: [mime: string, ext: string][] = [
  ["audio/webm;codecs=opus", "webm"],
  ["audio/ogg;codecs=opus", "ogg"],
  ["audio/mp4", "m4a"],
];
export const MAX_SECONDS = 120; // a WhatsApp-style note; longer ones are almost always mistakes
// The raw microphone, on purpose. The browser's call processing (noise suppression, echo
// cancellation, auto gain) gated whole words out of a real desktop-mic note: stretches at a flat
// -74 dBFS right after speech at -28 (6 Dec 2026, week 4 NOTES). Our pipeline copes with room
// noise itself (Silero VAD + Gemini / Whisper), it can't bring back a word that was never recorded.
export const MIC: MediaTrackConstraints = {
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false,
  channelCount: 1,
};
// level meter: loudness in dBFS mapped to 0..1 (speech sits around -40..-15)
const FLOOR_DB = -60;
const CEIL_DB = -10;
const STEP_MS = 45; // one bar of history per 45 ms, about 22 bars a second
export const QUIET_DB = -42; // the loudest moment below this: the mic is too far or turned down

/** 0..1 loudness from a block of samples (RMS in dBFS, clamped to the speech range). */
export function loudness(samples: Float32Array): { level: number; db: number } {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  const db = 10 * Math.log10(sum / Math.max(1, samples.length) + 1e-12);
  return { db, level: Math.min(1, Math.max(0, (db - FLOOR_DB) / (CEIL_DB - FLOOR_DB))) };
}

type Problem = "insecure" | "unsupported" | "denied" | "nomic" | "busy" | "upload" | "offline";
type Phase = "idle" | "asking" | "recording" | "recorded" | "sending" | "sent" | "error";
type Sent = { id: string; duration_s: number };

const PROBLEM_TEXT: Record<Problem, string> = {
  insecure:
    "The microphone only works on https:// or localhost. Open the dashboard on this PC, or through an https link.",
  unsupported: "This browser can't record audio. Use a recent Chrome, Edge, Firefox or Safari.",
  denied: "Microphone permission was refused. Allow it from the lock icon in the address bar, then try again.",
  nomic: "No microphone found. Plug one in (or check Windows sound settings) and try again.",
  busy: "The microphone is being used by another app. Close it and try again.",
  upload: "The API refused the recording.",
  offline: "No API running, so the recording can't be sent. Start everything with RUN_ME.",
};

export function pickFormat(isSupported: (mime: string) => boolean): [string, string] | null {
  return FORMATS.find(([mime]) => isSupported(mime)) ?? null;
}

function problemFrom(err: unknown): Problem {
  const name = err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "nomic";
  if (name === "NotReadableError" || name === "AbortError") return "busy";
  return "unsupported";
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export function VoiceRecorder({ onNote }: { onNote?: (id: string) => void } = {}) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [problem, setProblem] = useState<Problem | null>(null);
  const [detail, setDetail] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [quiet, setQuiet] = useState<"silent" | "quiet" | null>(null);
  const [mic, setMic] = useState(""); // which microphone, and what the browser really applied
  const [clip, setClip] = useState<{ url: string; blob: Blob; ext: string } | null>(null);
  const [sent, setSent] = useState<Sent | null>(null);
  const [calm, setCalm] = useState(false);

  const canvas = useRef<HTMLCanvasElement>(null);
  const meter = useRef<HTMLDivElement>(null); // reduced-motion level bar, set without re-rendering
  const loudest = useRef(-100);
  const live = useRef<{
    stream: MediaStream;
    ctx: AudioContext;
    recorder: MediaRecorder;
    frame: number;
    tick: number;
  } | null>(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setCalm(mq.matches);
    const on = (e: MediaQueryListEvent) => setCalm(e.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  const release = useCallback(() => {
    const l = live.current;
    if (!l) return;
    cancelAnimationFrame(l.frame);
    clearInterval(l.tick);
    l.stream.getTracks().forEach((t) => t.stop());
    void l.ctx.close();
    live.current = null;
  }, []);

  useEffect(() => release, [release]); // leaving the page always frees the mic
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip.url); }, [clip]);

  const fail = (p: Problem, extra = "") => {
    release();
    setProblem(p);
    setDetail(extra);
    setPhase("error");
  };

  // A scrolling loudness wave, like WhatsApp's: each bar is ~45 ms of the note, newest on the
  // right, moving left every frame (sub-bar offset) so it flows instead of jumping. Loudness is
  // RMS in dB with a fast attack and slow release, the way ears hear it. Drawn straight to the
  // canvas / meter element: no React state per frame.
  const draw = (analyser: AnalyserNode) => {
    const samples = new Float32Array(analyser.fftSize);
    const css = getComputedStyle(document.documentElement);
    // canvas needs real colour strings: read the theme tokens (globals.css), never hard-code them
    const mint = css.getPropertyValue("--color-mint").trim();
    const cyan = css.getPropertyValue("--color-cyan").trim() || mint;
    const history: number[] = [];
    let smooth = 0;
    let lastPush = performance.now();
    const began = lastPush;
    const loop = (t: number) => {
      if (!live.current) return;
      analyser.getFloatTimeDomainData(samples);
      const { level, db } = loudness(samples);
      loudest.current = Math.max(loudest.current, db);
      smooth += (level - smooth) * (level > smooth ? 0.55 : 0.12);
      while (t - lastPush >= STEP_MS) {
        history.push(smooth);
        if (history.length > 400) history.shift();
        lastPush += STEP_MS;
      }
      if (t - began > 2500 && loudest.current < FLOOR_DB + 5) setQuiet("silent");
      if (meter.current) meter.current.style.width = `${Math.round(smooth * 100)}%`;
      const c = canvas.current;
      const g = c?.getContext("2d");
      if (c && g) {
        const dpr = window.devicePixelRatio || 1;
        const w = Math.round(c.clientWidth * dpr);
        const h = Math.round(c.clientHeight * dpr);
        if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h });
        g.clearRect(0, 0, w, h);
        if (mint) {
          // no tokens (stylesheet not loaded) -> the canvas default fill, never a thrown error
          const grad = g.createLinearGradient(0, h, 0, 0);
          grad.addColorStop(0, mint);
          grad.addColorStop(1, cyan);
          g.fillStyle = grad;
        }
        const pitch = 7 * dpr; // bar + gap
        const bw = 4 * dpr;
        const shift = ((t - lastPush) / STEP_MS) * pitch; // smooth scroll between pushes
        const bars = [...history, smooth];
        for (let i = bars.length - 1, x = w - bw - shift + pitch; i >= 0 && x > -pitch; i--, x -= pitch) {
          const bh = Math.max(2 * dpr, bars[i] * h * 0.9);
          g.beginPath();
          g.roundRect(x, (h - bh) / 2, bw, bh, bw / 2);
          g.fill();
        }
      }
      live.current.frame = requestAnimationFrame(loop);
    };
    return requestAnimationFrame(loop);
  };

  const start = async () => {
    setProblem(null);
    setSent(null);
    setQuiet(null);
    loudest.current = -100;
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) return fail("insecure");
    if (typeof MediaRecorder === "undefined") return fail("unsupported");
    const format = pickFormat((m) => MediaRecorder.isTypeSupported(m));
    if (!format) return fail("unsupported");
    setPhase("asking");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: MIC });
      const track = stream.getAudioTracks()[0];
      const got = track?.getSettings() ?? {};
      // some browsers ignore a constraint; say what really happened, so a bad recording can be
      // traced to the mic or the browser instead of guessed at
      const cleaned = got.noiseSuppression || got.echoCancellation || got.autoGainControl;
      setMic(
        `${track?.label || "microphone"} · ${cleaned ? "browser processing ON" : "raw"}` +
          (got.sampleRate ? ` · ${Math.round(got.sampleRate / 1000)} kHz` : ""),
      );
    } catch (err) {
      return fail(problemFrom(err), err instanceof Error ? err.message : "");
    }
    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024; // ~21 ms of samples at 48 kHz per loudness reading
    ctx.createMediaStreamSource(stream).connect(analyser);
    const recorder = new MediaRecorder(stream, { mimeType: format[0] });
    const chunks: Blob[] = [];
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    recorder.onstop = () => {
      const blob = new Blob(chunks, { type: recorder.mimeType });
      release();
      if (loudest.current < QUIET_DB) setQuiet(loudest.current < FLOOR_DB + 5 ? "silent" : "quiet");
      setClip({ url: URL.createObjectURL(blob), blob, ext: format[1] });
      setPhase("recorded");
    };
    const began = performance.now();
    const tick = window.setInterval(() => {
      const s = (performance.now() - began) / 1000;
      setSeconds(s);
      if (s >= MAX_SECONDS && recorder.state === "recording") recorder.stop();
    }, 200);
    live.current = { stream, ctx, recorder, frame: 0, tick };
    live.current.frame = draw(analyser);
    recorder.start(250); // a chunk every 250 ms, so a crash loses at most a quarter second
    setSeconds(0);
    setPhase("recording");
  };

  const stop = () => {
    const r = live.current?.recorder;
    if (r && r.state === "recording") r.stop();
  };

  const send = async () => {
    if (!clip) return;
    if (!API_URL) return fail("offline");
    setPhase("sending");
    const form = new FormData();
    form.append("file", clip.blob, `browser-note.${clip.ext}`);
    form.append("source", "mic");
    try {
      // week 4: stored as a voice note and processed by the workflow (was: convert only)
      const res = await fetch(`${API_URL}/api/notes`, { method: "POST", body: form });
      const body = await res.json();
      if (!res.ok) return fail("upload", String(body?.detail ?? res.status));
      setSent({ id: body.id, duration_s: body.duration_s });
      setPhase("sent");
      onNote?.(body.id);
    } catch (err) {
      fail("offline", err instanceof Error ? err.message : "");
    }
  };

  const again = () => {
    setClip(null);
    setSent(null);
    setProblem(null);
    setSeconds(0);
    setQuiet(null);
    setPhase("idle");
  };

  const status =
    phase === "recording"
      ? `Recording ${clock(seconds)} of ${clock(MAX_SECONDS)}`
      : phase === "asking"
        ? "Waiting for microphone permission"
        : phase === "sending"
          ? "Sending to the API"
          : phase === "sent" && sent
            ? `Received: ${sent.duration_s.toFixed(1)} s, saved as ${sent.id}`
            : phase === "recorded"
              ? `Recorded ${clock(seconds)}. Listen, then send it.`
              : "";

  return (
    <div className="glass glow-edge p-5 md:p-8" data-testid="voice-recorder" data-phase={phase}>
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-display text-xl font-semibold">Record a voice note</h2>
        <span className="font-mono text-xs uppercase tracking-[0.18em] text-muted" aria-hidden>
          {clock(seconds)} / {clock(MAX_SECONDS)}
        </span>
      </div>

      <div className="mt-5 h-28 overflow-hidden rounded-2xl border border-line bg-white/[0.03]">
        {calm || phase !== "recording" ? (
          <div className="flex h-full flex-col justify-center gap-2 px-5">
            <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">input level</span>
            <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
              <div ref={meter} className="h-full w-0 rounded-full bg-mint" data-testid="level-meter" />
            </div>
          </div>
        ) : (
          <canvas ref={canvas} className="size-full" data-testid="visualiser" aria-hidden />
        )}
      </div>

      <p className="mt-4 min-h-6 text-sm text-muted" aria-live="polite" data-testid="recorder-status">
        {status}
      </p>
      {mic && phase !== "idle" && (
        <p className="truncate font-mono text-[11px] text-muted" data-testid="recorder-mic">
          {mic}
        </p>
      )}

      {quiet && (phase === "recording" || phase === "recorded") && (
        <p role="status" className="mt-2 text-sm text-amber" data-testid="recorder-quiet">
          {quiet === "silent"
            ? "We can't hear anything. Check the right microphone is chosen (lock icon in the address bar) and not muted."
            : "Very quiet recording. Move closer to the microphone or raise its level in Windows sound settings."}
        </p>
      )}

      {phase === "error" && problem && (
        <div role="alert" className="mt-3 flex gap-3 rounded-2xl border border-rose/40 bg-rose/10 p-4 text-sm">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-rose" />
          <div>
            <p data-testid="recorder-problem" data-problem={problem}>{PROBLEM_TEXT[problem]}</p>
            {detail && <p className="mt-1 font-mono text-xs text-muted">{detail.slice(0, 200)}</p>}
          </div>
        </div>
      )}

      {clip && phase !== "recording" && (
        <audio className="mt-4 w-full" controls src={clip.url} data-testid="playback" />
      )}

      {phase === "sent" && sent && (
        <p className="mt-3 flex items-center gap-2 font-mono text-xs text-mint" data-testid="recorder-sent">
          <CheckCircle2 className="size-4" /> {sent.id}
        </p>
      )}

      <div className="mt-5 flex flex-wrap gap-3">
        {(phase === "idle" || phase === "error" || phase === "asking") && (
          <button type="button" className={buttonClass({ size: "lg" })} onClick={start} disabled={phase === "asking"}>
            <Mic className="size-4" /> {phase === "error" ? "Try again" : "Record"}
          </button>
        )}
        {phase === "recording" && (
          <button type="button" className={buttonClass({ size: "lg" })} onClick={stop}>
            <Square className="size-4" /> Stop
          </button>
        )}
        {(phase === "recorded" || phase === "sending") && (
          <button type="button" className={buttonClass({ size: "lg" })} onClick={send} disabled={phase === "sending"}>
            <Upload className="size-4" /> Send to the API
          </button>
        )}
        {(phase === "recorded" || phase === "sent") && (
          <button type="button" className={buttonClass({ variant: "ghost", size: "lg" })} onClick={again}>
            <RotateCcw className="size-4" /> Record again
          </button>
        )}
      </div>
    </div>
  );
}
