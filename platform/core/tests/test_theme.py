"""Theme tokens (light and automatic dark) and the base page layout."""

import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "static"

DARK_MEDIA = "@media (prefers-color-scheme: dark)"
DECLARATION = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")


def _block_after(css: str, start: int) -> str:
    """Return the text between the brace opened at or after `start` and its matching brace."""
    open_at = css.index("{", start)
    depth = 0
    for index in range(open_at, len(css)):
        if css[index] == "{":
            depth += 1
        elif css[index] == "}":
            depth -= 1
            if depth == 0:
                return css[open_at + 1 : index]
    raise ValueError("unbalanced braces in tokens.css")


def parse_tokens(path: Path, theme: str) -> dict[str, str]:
    """Custom properties of the light `:root`, overlaid by the dark media block for 'dark'."""
    css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    tokens = dict(DECLARATION.findall(_block_after(css, css.index(":root"))))
    if theme == "dark":
        tokens.update(DECLARATION.findall(_block_after(css, css.index(DARK_MEDIA))))
    return {name: value.strip() for name, value in tokens.items()}


def _luminance(hex_colour: str) -> float:
    """WCAG 2 relative luminance of a #rrggbb colour."""
    value = hex_colour.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(fg: str, bg: str) -> float:
    """WCAG 2 contrast ratio between two #rrggbb colours."""
    lighter, darker = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_contrast_helper_matches_known_values():
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_tokens_have_dark_theme():
    css = (STATIC / "css/tokens.css").read_text(encoding="utf-8")
    assert "@media (prefers-color-scheme: dark)" in css
    assert "--accent: #1f3a5f" in css


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_contrast_at_least_4_5(theme):
    tokens = parse_tokens(STATIC / "css/tokens.css", theme)
    for fg, bg in [
        ("--txt", "--bg"),
        ("--dim", "--bg"),
        ("--txt", "--card"),
        ("--accent", "--bg"),
        ("--accent-ink", "--accent"),
    ]:
        assert contrast(tokens[fg], tokens[bg]) >= 4.5, (theme, fg, bg)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_focus_ring_visible_on_its_backgrounds(theme):
    """WCAG 1.4.11: a non-text indicator needs 3:1 against what surrounds it."""
    tokens = parse_tokens(STATIC / "css/tokens.css", theme)
    for bg in ("--bg", "--card"):
        assert contrast(tokens["--focus"], tokens[bg]) >= 3, (theme, bg)


def test_dark_theme_is_slate_not_black():
    dark = parse_tokens(STATIC / "css/tokens.css", "dark")
    light = parse_tokens(STATIC / "css/tokens.css", "light")
    assert dark["--bg"] != light["--bg"]
    assert dark["--bg"].lower() not in {"#000", "#000000"}
    assert _luminance(dark["--bg"]) > _luminance("#0c0c0c")


@pytest.mark.django_db
def test_base_page_links_static_and_names_project(client):
    page = client.get("/").content.decode()
    assert "css/tokens.css" in page and "css/site.css" in page and "js/site.js" in page
    assert "Rights of Minds" in page and "Before We Know" in page
    assert 'dir="ltr"' in page
    assert "https://" not in page.split("<body")[0].replace("https://www.gnu.org", "")


@pytest.mark.django_db
def test_base_page_names_main_navigation(client):
    page = client.get("/").content.decode()
    assert 'aria-label="Main"' in page
    assert 'href="/journal/"' in page
    assert 'aria-current="page"' in page


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_status_colours_readable_on_their_soft_background(theme):
    tokens = parse_tokens(STATIC / "css/tokens.css", theme)
    for fg, bg in [
        ("--dim", "--card"),
        ("--ok", "--ok-soft"),
        ("--contest", "--contest-soft"),
        ("--ai", "--ai-soft"),
        ("--txt", "--accent-soft"),
    ]:
        assert contrast(tokens[fg], tokens[bg]) >= 4.5, (theme, fg, bg)


def test_site_css_keeps_colours_and_motion_in_tokens():
    css = re.sub(
        r"/\*.*?\*/", "", (STATIC / "css/site.css").read_text(encoding="utf-8"), flags=re.S
    )
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css), "colour outside tokens.css"
    assert not re.search(r"\d+m?s\b", css), "duration outside tokens.css"
    assert "cubic-bezier" not in css


def test_site_css_animates_only_transform_opacity_filter():
    css = re.sub(
        r"/\*.*?\*/", "", (STATIC / "css/site.css").read_text(encoding="utf-8"), flags=re.S
    )
    allowed = {"transform", "opacity", "filter"}
    for value in re.findall(r"transition(?:-property)?\s*:\s*([^;]+);", css):
        for part in value.split(","):
            assert part.split()[0] in allowed, value
    for match in re.finditer(r"@keyframes\s+[\w-]+", css):
        frames = _block_after(css, match.end())
        animated = set(re.findall(r"([\w-]+)\s*:", frames))
        assert animated <= allowed, (match.group(), animated)


def test_position_map_is_static():
    """Animations mark real events only: the map is read, not played, as the page loads."""
    rules = _rules((STATIC / "css/site.css").read_text(encoding="utf-8"))
    for group, body in rules:
        if any(".position-map" in selector for selector in group):
            assert "animation" not in body, group


def test_site_css_uses_logical_properties_only():
    css = re.sub(
        r"/\*.*?\*/", "", (STATIC / "css/site.css").read_text(encoding="utf-8"), flags=re.S
    )
    physical = r"(?<![\w-])(left|right|(margin|padding|border)-(left|right)(-\w+)?)\s*:"
    assert not re.search(physical, css)
    assert not re.search(r"text-align:\s*(left|right)", css)


def test_reduced_motion_keeps_only_fades():
    css = (STATIC / "css/site.css").read_text(encoding="utf-8")
    reduced = _block_after(css, css.index("@media (prefers-reduced-motion: reduce)"))
    assert "transform" not in reduced
    names = set(re.findall(r"animation-name:\s*([\w-]+)", reduced))
    assert names and names <= {"rom-fade-in", "rom-fade-out"}


def test_site_js_exposes_event_helpers():
    js = (STATIC / "js/site.js").read_text(encoding="utf-8")
    assert "window.rom = { arrive: arrive, roll: roll, flash: flash, cascade: cascade }" in js


def test_site_js_reloads_when_an_htmx_request_is_refused_for_want_of_a_session():
    js = (STATIC / "js/site.js").read_text(encoding="utf-8")
    handler = js[js.index('addEventListener("htmx:responseError"') :]
    assert "status === 401 || status === 403" in handler
    assert "window.location.reload()" in handler


def _rules(css: str) -> list[tuple[list[str], str]]:
    """Top-level-ish (selectors, body) pairs of a stylesheet without nested blocks."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [
        ([sel.strip() for sel in selectors.split(",")], body)
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    ]


def test_pressed_buttons_keep_their_own_text_colour():
    """A link styled as a button must not take the link's pressed colour (unreadable on accent)."""
    rules = _rules((STATIC / "css/site.css").read_text(encoding="utf-8"))
    selectors = [sel for group, _ in rules for sel in group]
    assert "a:active" not in selectors, "bare a:active outranks .btn--primary"

    def colour_of(selector):
        return [
            re.search(r"(?<![\w-])color:\s*([^;]+);", body).group(1).strip()
            for group, body in rules
            if selector in group and re.search(r"(?<![\w-])color:", body)
        ]

    assert colour_of(".btn--primary:active") == ["var(--accent-ink)"]
    assert colour_of(".btn--primary:hover") == ["var(--accent-ink)"]
    assert colour_of(".btn:active") == ["var(--accent)"]


STATE_TOKENS = re.compile(r"var\(--(ok|contest)(-soft)?\)")
SIDE = re.compile(r"--(pro|con)\b")


def test_for_and_against_get_the_same_neutral_treatment():
    """A side of the debate is not a state: no state colour on .card--pro or .card--con, and
    every rule that styles one side styles the other alike."""
    rules = _rules((STATIC / "css/site.css").read_text(encoding="utf-8"))
    sided = [(group, body) for group, body in rules if any(SIDE.search(s) for s in group)]
    assert sided
    for group, body in sided:
        assert not STATE_TOKENS.search(body), group
        sides = {
            side: sorted(SIDE.sub("--side", s) for s in group if f"--{side}" in s)
            for side in ("pro", "con")
        }
        assert sides["pro"] == sides["con"], group


def test_page_load_arrivals_are_visible_without_script():
    """Only a class that site.js adds hides what arrives on load; no rule hides the server's
    marks themselves, so the page reads in full without script."""
    rules = _rules((STATIC / "css/site.css").read_text(encoding="utf-8"))
    for group, body in rules:
        if any(re.search(r"data-(new|arrive|cascade|flash)", sel) for sel in group):
            assert not re.search(
                r"opacity\s*:\s*0|visibility\s*:\s*hidden|display\s*:\s*none", body
            )
    held = [body for group, body in rules if ".is-held" in group]
    assert held and "opacity: 0" in held[0]


def test_page_load_arrivals_start_after_the_first_paint():
    js = (STATIC / "js/site.js").read_text(encoding="utf-8")
    assert 'classList.add("is-held")' in js
    after = js[js.index("function afterFirstPaint") :]
    assert after.count("requestAnimationFrame") >= 2
    assert "afterFirstPaint(function" in js
