// Drifting aurora behind every page. Pure CSS (transform-only animation, no blur filters), so it
// costs almost nothing. The 60 FPS WebGL fluid canvas replaces it in week 4 (PLAN.md).
export default function Aurora() {
  return (
    <div className="aurora" aria-hidden>
      <span className="blob blob-a" />
      <span className="blob blob-b" />
      <span className="blob blob-c" />
      <span className="blob blob-d" />
      <div className="swirl" />
      <div className="grid" />
      <div className="grain" />
      <div className="vignette" />
    </div>
  );
}
