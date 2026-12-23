"""
Catppuccin colour palettes for the interface (https://catppuccin.com,
MIT licence): Latte for the light mode, Frappé / Macchiato / Mocha for the
dark one, with a choice of accent.

The colours are turned into the design tokens of Theme.qml (bg, surface,
text, accent, ok/warn/danger and their soft/line variants). Catppuccin's
own text colours don't all reach WCAG AA (4.5:1) on every background the
app uses — Latte's green or yellow on its base, notably — so each
foreground is nudged (darkened on Latte, lightened on the dark flavours)
just enough to pass: tests/test_accessibility.py checks every combination.
"""

from __future__ import annotations

FLAVORS = {
    "latte": {
        "rosewater": "#dc8a78", "flamingo": "#dd7878", "pink": "#ea76cb", "mauve": "#8839ef",
        "red": "#d20f39", "maroon": "#e64553", "peach": "#fe640b", "yellow": "#df8e1d",
        "green": "#40a02b", "teal": "#179299", "sky": "#04a5e5", "sapphire": "#209fb5",
        "blue": "#1e66f5", "lavender": "#7287fd", "text": "#4c4f69", "subtext1": "#5c5f77",
        "subtext0": "#6c6f85", "overlay2": "#7c7f93", "overlay1": "#8c8fa1", "overlay0": "#9ca0b0",
        "surface2": "#acb0be", "surface1": "#bcc0cc", "surface0": "#ccd0da", "base": "#eff1f5",
        "mantle": "#e6e9ef", "crust": "#dce0e8",
    },
    "frappe": {
        "rosewater": "#f2d5cf", "flamingo": "#eebebe", "pink": "#f4b8e4", "mauve": "#ca9ee6",
        "red": "#e78284", "maroon": "#ea999c", "peach": "#ef9f76", "yellow": "#e5c890",
        "green": "#a6d189", "teal": "#81c8be", "sky": "#99d1db", "sapphire": "#85c1dc",
        "blue": "#8caaee", "lavender": "#babbf1", "text": "#c6d0f5", "subtext1": "#b5bfe2",
        "subtext0": "#a5adce", "overlay2": "#949cbb", "overlay1": "#838ba7", "overlay0": "#737994",
        "surface2": "#626880", "surface1": "#51576d", "surface0": "#414559", "base": "#303446",
        "mantle": "#292c3c", "crust": "#232634",
    },
    "macchiato": {
        "rosewater": "#f4dbd6", "flamingo": "#f0c6c6", "pink": "#f5bde6", "mauve": "#c6a0f6",
        "red": "#ed8796", "maroon": "#ee99a0", "peach": "#f5a97f", "yellow": "#eed49f",
        "green": "#a6da95", "teal": "#8bd5ca", "sky": "#91d7e3", "sapphire": "#7dc4e4",
        "blue": "#8aadf4", "lavender": "#b7bdf8", "text": "#cad3f5", "subtext1": "#b8c0e0",
        "subtext0": "#a5adcb", "overlay2": "#939ab7", "overlay1": "#8087a2", "overlay0": "#6e738d",
        "surface2": "#5b6078", "surface1": "#494d64", "surface0": "#363a4f", "base": "#24273a",
        "mantle": "#1e2030", "crust": "#181926",
    },
    "mocha": {
        "rosewater": "#f5e0dc", "flamingo": "#f2cdcd", "pink": "#f5c2e7", "mauve": "#cba6f7",
        "red": "#f38ba8", "maroon": "#eba0ac", "peach": "#fab387", "yellow": "#f9e2af",
        "green": "#a6e3a1", "teal": "#94e2d5", "sky": "#89dceb", "sapphire": "#74c7ec",
        "blue": "#89b4fa", "lavender": "#b4befe", "text": "#cdd6f4", "subtext1": "#bac2de",
        "subtext0": "#a6adc8", "overlay2": "#9399b2", "overlay1": "#7f849c", "overlay0": "#6c7086",
        "surface2": "#585b70", "surface1": "#45475a", "surface0": "#313244", "base": "#1e1e2e",
        "mantle": "#181825", "crust": "#11111b",
    },
}
DARK_FLAVORS = ("frappe", "macchiato", "mocha")
ACCENTS = ("mauve", "blue", "teal", "green", "peach", "pink", "lavender")
PALETTES = ("default", "catppuccin")

TEXT = ("text", "muted", "faint", "accent", "ok", "warn", "danger")
BACKGROUNDS = ("bg", "side", "surface", "surface2", "hover")


# ── colour maths ────────────────────────────────────────────────────────────────

def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in c)


def mix(a: str, b: str, t: float) -> str:
    """a blended into b: t = 0 → b, t = 1 → a."""
    return _hex(x * t + y * (1 - t) for x, y in zip(_rgb(a), _rgb(b)))


def luminance(h: str) -> float:
    c = [v / 255 for v in _rgb(h)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(fg: str, backgrounds, dark: bool, ratio: float = 4.6) -> str:
    """fg, moved towards white (dark mode) or black (light mode) in small
    steps until it reaches `ratio` on every background."""
    target = "#ffffff" if dark else "#000000"
    c = fg
    for i in range(1, 41):
        if all(contrast(c, b) >= ratio for b in backgrounds):
            return c
        c = mix(target, fg, i / 40)
    return target


# ── tokens ─────────────────────────────────────────────────────────────────────

def tokens(flavor: str, accent: str = "mauve") -> dict:
    """The Theme.qml colour tokens of a Catppuccin flavour."""
    p = FLAVORS[flavor if flavor in FLAVORS else "mocha"]
    accent = accent if accent in ACCENTS else "mauve"
    dark = flavor != "latte"
    t = {
        "bg": p["mantle"], "side": p["crust"], "surface": p["base"],
        "surface2": mix(p["surface0"], p["base"], 0.55 if dark else 0.45),
        "hover": mix(p["surface0"], p["base"], 0.8 if dark else 0.7),
        "border": p["surface0"] if dark else mix(p["surface1"], p["base"], 0.7),
    }

    def soft(color, amount):
        return mix(color, t["surface"], amount)

    raw = {"accent": p[accent], "ok": p["green"], "warn": p["peach"] if not dark else p["yellow"],
           "danger": p["red"]}
    for key, color in raw.items():
        t[key + "soft"] = soft(color, 0.14 if dark else 0.12)
        t[key + "line"] = soft(color, 0.40 if dark else 0.45)
    if not dark:
        t["warnsoft"] = soft(p["yellow"], 0.16)
        t["warnline"] = soft(p["yellow"], 0.5)
    on_soft = [t["accentsoft"], t["oksoft"], t["warnsoft"], t["dangersoft"]]
    bgs = [t[b] for b in BACKGROUNDS]

    t["text"] = readable(p["text"], bgs + on_soft, dark)
    t["muted"] = readable(p["subtext1"], bgs + on_soft, dark)
    t["faint"] = readable(p["subtext0"], bgs + [t["accentsoft"]], dark)
    for key in ("accent", "ok", "warn", "danger"):
        t[key] = readable(raw[key], bgs + [t[key + "soft"]], dark)

    # filled buttons: the accent itself, with text in the base colour
    # (dark flavours) or white (Latte) — darkened/lightened until readable
    t["accentbg"] = raw["accent"]
    t["onaccent"] = p["crust"] if dark else "#ffffff"
    if contrast(t["onaccent"], t["accentbg"]) < 4.6:
        t["accentbg"] = readable(raw["accent"], [t["onaccent"]], dark)
    return t


def palette_tokens(palette: str, flavor: str, accent: str) -> tuple[dict, dict]:
    """(light tokens, dark tokens) for Theme.qml; ({}, {}) = the default design."""
    if palette != "catppuccin":
        return {}, {}
    return tokens("latte", accent), tokens(flavor if flavor in DARK_FLAVORS else "mocha", accent)


SWATCHES = {a: (FLAVORS["latte"][a], FLAVORS["mocha"][a]) for a in ACCENTS}
