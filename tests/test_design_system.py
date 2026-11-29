"""Cyber-Glass rules that a typecheck can't catch: tokens only, readable contrast, 40 px taps.

Contrast uses the WCAG 2.x formula on the real token values from globals.css, against the ink
background and against a glass card (panel colour composited over ink).
"""

import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
CSS = (FRONTEND / "app" / "globals.css").read_text(encoding="utf-8")
# the only literal colour allowed outside globals.css: <meta name="theme-color"> needs a string
ALLOWED_LITERALS = {("app/layout.tsx", "#04070b")}
UI_PARTS = ("Button", "Card", "Badge", "Metric", "States", "Field")


def theme_tokens() -> dict[str, str]:
    theme = CSS[CSS.index("@theme {") :]
    return dict(re.findall(r"--color-([a-z-]+):\s*([^;]+);", theme))


def rgb(value: str) -> tuple[float, float, float, float]:
    value = value.strip()
    if value.startswith("#"):
        h = value[1:]
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    m = re.fullmatch(r"rgb\((\d+) (\d+) (\d+)(?: / ([\d.]+))?\)", value)
    assert m, f"can't parse colour {value!r}"
    r, g, b, a = m.groups()
    return int(r), int(g), int(b), float(a) if a else 1.0


def over(top: str, bottom: str) -> tuple[float, float, float]:
    r1, g1, b1, a = rgb(top)
    r2, g2, b2, _ = rgb(bottom)
    return tuple(c1 * a + c2 * (1 - a) for c1, c2 in zip((r1, g1, b1), (r2, g2, b2), strict=True))


def luminance(c: tuple[float, ...]) -> float:
    def ch(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


TOKENS = theme_tokens()
INK = rgb(TOKENS["ink"])[:3]
CARD = over(TOKENS["panel"], TOKENS["ink"])


def test_all_status_colours_exist():
    for name in ("ink", "panel", "text", "muted", "mint", "cyan", "violet", "amber", "rose"):
        assert name in TOKENS, f"--color-{name} missing from @theme"


@pytest.mark.parametrize("name", ["text", "muted", "mint", "cyan", "violet", "amber", "rose"])
@pytest.mark.parametrize(("surface", "bg"), [("ink", INK), ("card", CARD)])
def test_text_tokens_pass_aa_contrast(name, surface, bg):
    ratio = contrast(rgb(TOKENS[name])[:3], bg)
    assert ratio >= 4.5, f"{name} on {surface}: {ratio:.2f}:1, AA body text needs 4.5:1"


def test_dark_text_on_mint_button_passes_aa():
    assert contrast(INK, rgb(TOKENS["mint"])[:3]) >= 4.5


def component_files():
    for folder in ("app", "components", "lib"):
        for p in (FRONTEND / folder).rglob("*.ts*"):
            yield p.relative_to(FRONTEND).as_posix(), p.read_text(encoding="utf-8")


def test_components_use_tokens_not_literal_colours():
    found = []
    for rel, text in component_files():
        for lit in re.findall(r"#[0-9a-fA-F]{6}\b|rgba?\([^)]*\)", text):
            if (rel, lit) not in ALLOWED_LITERALS:
                found.append(f"{rel}: {lit}")
    assert not found, "use a token from globals.css instead:\n" + "\n".join(found)


def test_every_ui_part_exists_and_is_on_the_design_page():
    page = (FRONTEND / "app" / "design" / "page.tsx").read_text(encoding="utf-8")
    for part in UI_PARTS:
        assert (FRONTEND / "components" / "ui" / f"{part}.tsx").is_file()
        assert f"@/components/ui/{part}" in page, f"/design doesn't show {part}"


def test_controls_have_40px_tap_targets():
    for part in ("Button", "Field"):
        assert "min-h-10" in (FRONTEND / "components" / "ui" / f"{part}.tsx").read_text(
            encoding="utf-8"
        ), f"{part} must be at least 40 px tall (min-h-10)"


def test_field_wires_hint_and_error_for_screen_readers():
    field = (FRONTEND / "components" / "ui" / "Field.tsx").read_text(encoding="utf-8")
    assert "aria-describedby" in field and "aria-invalid" in field and "htmlFor" in field


def test_reduced_motion_stops_animation():
    block = CSS[CSS.index("prefers-reduced-motion") :]
    assert "animation: none" in block and "transition: none" in block


def test_no_blur_filter_on_animated_layers():
    # backdrop-filter on still glass is fine; filter: blur() on a moving layer costs the GPU
    for rule in re.findall(r"\.aurora[^{]*\{[^}]*\}", CSS):
        assert "filter: blur" not in rule
