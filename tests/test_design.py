"""Contrast (WCAG AA), layout at two widths, and keyboard use."""
import re
import pytest
from sir import data

CSS = (data.ROOT / "web" / "src" / "styles.css").read_text(encoding="utf8")
TOKENS = dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", CSS))

def luminance(hex_colour):
    parts = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast(a, b):
    hi, lo = sorted((luminance(TOKENS[a]), luminance(TOKENS[b])), reverse=True)
    return (hi + 0.05) / (lo + 0.05)

@pytest.mark.parametrize("surface", ["bg", "card", "lavender", "mint", "peach", "sky", "rose", "line"])
@pytest.mark.parametrize("ink", ["text", "muted"])
def test_text_contrast(ink, surface):
    assert contrast(ink, surface) >= 4.5

def test_button_and_mark_contrast():
    assert contrast("on-primary", "primary") >= 4.5
    for mark in ("primary", "accent", "control"):  # chart marks and control borders need 3:1
        assert contrast(mark, "card") >= 3

@pytest.mark.parametrize("width", [1280, 390])
def test_no_sideways_scrolling_on_any_page(page, width):
    page.set_viewport_size({"width": width, "height": 850})
    page.get_by_role("button", name="Create plan").click()
    page.get_by_test_id("results").wait_for()
    for name in ("Brief", "Plan", "Creators", "Compare", "History", "Data and accuracy"):
        page.get_by_role("button", name=name, exact=True).click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, name

def test_keyboard_only(page):
    page.get_by_role("button", name="Create plan").focus()
    page.keyboard.press("Enter")
    page.get_by_test_id("results").wait_for()
    page.get_by_role("button", name="Creators", exact=True).focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Details").first.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog")
    dialog.wait_for()
    assert page.evaluate("!!document.activeElement.closest('dialog')")
    page.keyboard.press("Escape")
    dialog.wait_for(state="detached")
