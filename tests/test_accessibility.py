"""Accessibility rules of the Qt interface that can be checked on the
source: text contrast of the colour tokens (WCAG AA, 4.5:1) in both themes,
an accessible name on every icon-only button, a visible focus on every
custom button."""

import glob
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
QML_DIR = os.path.join(ROOT, "gui_qt", "qml")
THEME = os.path.join(QML_DIR, "components", "Theme.qml")


def tokens():
    src = open(THEME, encoding="utf-8").read()
    return {m[0]: (m[1], m[2]) for m in
            re.findall(r'property color (\w+):\s+tok\("\w+", "(#\w{6})", "(#\w{6})"\)', src)}


def luminance(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


TEXT = ("text", "muted", "faint", "accent", "ok", "warn", "danger")
BACKGROUNDS = ("bg", "side", "surface", "surface2", "hover")
SOFT = [("accent", "accentsoft"), ("ok", "oksoft"), ("warn", "warnsoft"), ("danger", "dangersoft"),
        ("onaccent", "accentbg"), ("text", "accentsoft"), ("muted", "accentsoft"), ("faint", "accentsoft"),
        ("muted", "warnsoft"), ("muted", "oksoft"), ("text", "warnsoft"), ("text", "dangersoft")]


@pytest.mark.parametrize("theme", [0, 1], ids=["clair", "sombre"])
def test_text_contrast(theme):
    t = tokens()
    pairs = [(f, b) for f in TEXT for b in BACKGROUNDS] + SOFT
    low = [(f, b, round(contrast(t[f][theme], t[b][theme]), 2)) for f, b in pairs
           if contrast(t[f][theme], t[b][theme]) < 4.5]
    assert not low, low


@pytest.mark.parametrize("flavor", ["latte", "frappe", "macchiato", "mocha"])
def test_catppuccin_text_contrast(flavor):
    """Every accent of every Catppuccin flavour keeps WCAG AA (gui_qt/palettes.py
    nudges the colours that don't), and gives every token Theme.qml uses."""
    from gui_qt import palettes
    names = set(tokens())
    for accent in palettes.ACCENTS:
        t = palettes.tokens(flavor, accent)
        assert names - {"shadow", "focus", "grub"} <= set(t), names - set(t)
        pairs = [(f, b) for f in TEXT for b in BACKGROUNDS] + SOFT
        low = [(f, b, round(contrast(t[f], t[b]), 2)) for f, b in pairs if contrast(t[f], t[b]) < 4.5]
        assert not low, (accent, low)


def qml_files():
    return glob.glob(os.path.join(QML_DIR, "**", "*.qml"), recursive=True)


def blocks(src, type_name):
    """Bodies of `TypeName { ... }` blocks (balanced braces)."""
    for m in re.finditer(r"\b%s\s*\{" % type_name, src):
        depth, i = 0, m.end() - 1
        while i < len(src):
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            if depth == 0:
                yield src[m.end():i]
                break
            i += 1


def test_icon_buttons_have_a_label():
    missing = []
    for path in qml_files():
        if path.endswith("IconButton.qml"):
            continue
        src = open(path, encoding="utf-8").read()
        for body in blocks(src, "IconButton"):
            if not re.search(r"\blabel\s*:", body):
                missing.append((os.path.basename(path), body.strip()[:60]))
    assert not missing, missing


def test_custom_buttons_show_focus():
    """Every AbstractButton drawn by hand uses visualFocus somewhere, and
    can take the keyboard focus."""
    bad = []
    for path in qml_files():
        src = open(path, encoding="utf-8").read()
        for body in blocks(src, "AbstractButton"):
            if "background" in body and "visualFocus" not in body and "activeFocus" not in body:
                bad.append((os.path.basename(path), body.strip()[:60]))
    assert not bad, bad


def test_checkboxes_with_a_custom_label_keep_their_name():
    """A CheckBox whose text is drawn by a custom contentItem loses its
    accessible name unless it sets Accessible.name."""
    bad = []
    for path in qml_files():
        src = open(path, encoding="utf-8").read()
        for body in blocks(src, "CheckBox"):
            if "contentItem" in body and "Accessible.name" not in body:
                bad.append((os.path.basename(path), body.strip()[:60]))
    assert not bad, bad
