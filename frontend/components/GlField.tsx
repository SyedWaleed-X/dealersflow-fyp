"use client";

// A WebGL2 "signal field" behind the hero: flowing contour lines in the theme's mint, cyan and
// violet, like a voice note's waveform spread over a map. Week 4 PLAN: "60 FPS WebGL canvas".
// Budget rules that keep it at 60 FPS on a laptop iGPU:
//   * one full-screen triangle, one fragment shader, no textures, no blur;
//   * device pixel ratio capped at 1.5, the canvas sized to its box, not the window, and the
//     resolution lowered (to 40% at most) while a 1 s sample is under 50 FPS;
//   * paused when off screen (IntersectionObserver) or the tab is hidden;
//   * prefers-reduced-motion: one still frame, no loop.
// The measured frame rate is written to data-fps (the smoke check reads it). Colours come from
// the CSS @theme tokens, so there are no hex values here. No WebGL2: renders nothing, the CSS
// aurora behind it stays.
import { useEffect, useRef } from "react";

const VERT = `#version 300 es
in vec2 p;
void main() { gl_Position = vec4(p, 0.0, 1.0); }`;

const FRAG = `#version 300 es
precision highp float;
uniform vec2 res;
uniform float t;
uniform vec3 c1;
uniform vec3 c2;
uniform vec3 c3;
out vec4 o;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int k = 0; k < 4; k++) { v += a * noise(p); p *= 2.03; a *= 0.5; }
  return v;
}
void main() {
  vec2 uv = gl_FragCoord.xy / res;
  vec2 p = (gl_FragCoord.xy - 0.5 * res) / res.y;
  float h = fbm(p * 1.6 + vec2(t * 0.05, -t * 0.03));
  h += 0.25 * sin(p.x * 6.0 + t * 0.6) * exp(-4.0 * p.y * p.y);   // the "voice" band
  float lines = abs(fract(h * 9.0) - 0.5) / fwidth(h * 9.0);
  float line = 1.0 - clamp(lines, 0.0, 1.0);
  vec3 col = mix(c2, c1, smoothstep(0.25, 0.75, uv.x + 0.15 * sin(t * 0.2)));
  col = mix(col, c3, smoothstep(0.55, 1.0, h));
  float fade = smoothstep(0.0, 0.25, uv.y) * smoothstep(1.0, 0.7, uv.y) * smoothstep(0.0, 0.2, uv.x);
  o = vec4(col * line * 0.55 * fade, line * 0.55 * fade);
}`;

function token(name: string): [number, number, number] {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const m = v.match(/^#([0-9a-f]{6})$/i);
  if (!m) return [0.2, 0.9, 0.65];
  const n = parseInt(m[1], 16);
  return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function compile(gl: WebGL2RenderingContext, type: number, src: string): WebGLShader {
  const s = gl.createShader(type)!;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? "shader");
  return s;
}

export function GlField({ className = "" }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const gl = canvas?.getContext("webgl2", { antialias: false, premultipliedAlpha: true, alpha: true });
    if (!canvas || !gl) return;
    let prog: WebGLProgram;
    try {
      prog = gl.createProgram()!;
      gl.attachShader(prog, compile(gl, gl.VERTEX_SHADER, VERT));
      gl.attachShader(prog, compile(gl, gl.FRAGMENT_SHADER, FRAG));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog) ?? "link");
    } catch (err) {
      canvas.dataset.error = err instanceof Error ? err.message.slice(0, 120) : "webgl";
      return;
    }
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const u = (n: string) => gl.getUniformLocation(prog, n);
    gl.uniform3fv(u("c1"), token("--color-mint"));
    gl.uniform3fv(u("c2"), token("--color-cyan"));
    gl.uniform3fv(u("c3"), token("--color-violet"));
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let visible = true;
    let frames = 0;
    let since = performance.now();
    let scale = 1; // render resolution; lowered when a 1 s sample is under 50 FPS
    const t0 = performance.now();

    const size = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5) * scale;
      const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
      const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
        gl.viewport(0, 0, w, h);
      }
      gl.uniform2f(u("res"), w, h);
    };
    const draw = (now: number) => {
      size();
      gl.uniform1f(u("t"), still ? 12.0 : (now - t0) / 1000);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const loop = (now: number) => {
      draw(now);
      frames++;
      if (now - since >= 1000) {
        const fps = Math.round((frames * 1000) / (now - since));
        canvas.dataset.fps = String(fps);
        // slow GPU (or software rendering): draw fewer pixels, the CSS still stretches the
        // canvas to its box. Measured: SwiftShader 26 FPS at full size (week 4 NOTES).
        if (fps < 50 && scale > 0.4) scale = Math.max(0.4, scale * 0.7);
        canvas.dataset.scale = scale.toFixed(2);
        frames = 0;
        since = now;
      }
      if (visible && !document.hidden) raf = requestAnimationFrame(loop);
    };
    const resume = () => {
      cancelAnimationFrame(raf);
      if (!still && visible && !document.hidden) {
        since = performance.now();
        frames = 0;
        raf = requestAnimationFrame(loop);
      }
    };
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      resume();
    });
    io.observe(canvas);
    document.addEventListener("visibilitychange", resume);
    if (still) {
      draw(performance.now());
      canvas.dataset.fps = "still";
    } else resume();

    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      document.removeEventListener("visibilitychange", resume);
      gl.deleteBuffer(buf);
      gl.deleteProgram(prog);
    };
  }, []);

  return <canvas ref={ref} aria-hidden data-testid="gl-field" className={`pointer-events-none ${className}`} />;
}
