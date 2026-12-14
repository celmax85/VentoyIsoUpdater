"""
Ready-made boot menu themes ("Choisir un thème" in Personnaliser), drawn
here: every picture is generated, nothing is downloaded or bundled.

    build(preset_id, W, H) -> (theme.txt text, {file name: png bytes})

Each preset is a small description (colours, shapes, layout); "blank" is
the start-from-scratch one: a theme.txt with a plain menu and no picture,
to fill element by element in the editor.

Fonts: GRUB only draws .pf2 fonts, and Ventoy always loads its Unifont;
every preset uses it (any size asks for that one font), so a preset works
on any drive without installing fonts.
"""

from __future__ import annotations

import io
import math
from typing import Optional

from core.grub_theme import NINE, VSLICE, pattern_files, selection_pieces

FONT = "Unifont Regular 16"

# shape of a preset:
#   bg:      ("gradient" | "glow" | "dunes" | "grid" | "scanlines", colours…)
#   layout:  "center" (card in the middle) | "left" (panel on the left) | "wide" (no frame, wide list)
#   menu:    (fill RGBA, outline RGBA, radius) or None (no frame)
#   select:  (fill RGBA, outline RGBA, radius)
#   text / selected / muted / accent: "#rrggbb"
PRESETS = [
    {
        "id": "minuit",
        "name": ("Minuit", "Midnight"),
        "desc": ("Bleu nuit, une lueur turquoise, le menu au centre dans une carte translucide.",
                 "Night blue with a teal glow, the menu centred in a translucent card."),
        "bg": ("glow", (9, 14, 28), (18, 38, 58), [((0.78, 0.2), (45, 212, 191), 0.55),
                                                 ((0.15, 0.9), (59, 130, 246), 0.45)]),
        "layout": "center",
        "menu": ((14, 22, 38, 200), (80, 110, 140, 200), 16),
        "select": ((20, 150, 140, 220), (94, 234, 212, 255), 10),
        "text": "#c9d4e0", "selected": "#ffffff", "muted": "#7f8ea3", "accent": "#5eead4",
        "title": "",
    },
    {
        "id": "aube",
        "name": ("Aube", "Dawn"),
        "desc": ("Clair et chaleureux : un dégradé pêche et crème, du texte sombre, des coins doux.",
                 "Light and warm: a peach and cream gradient, dark text, soft corners."),
        "bg": ("dunes", (253, 242, 228), (246, 205, 180), [(232, 160, 130), (240, 186, 156), (250, 220, 196)]),
        "layout": "center",
        "menu": ((255, 252, 248, 225), (226, 190, 168, 255), 18),
        "select": ((214, 96, 70, 235), (190, 74, 50, 255), 12),
        "text": "#4a3a33", "selected": "#ffffff", "muted": "#8a6f62", "accent": "#b4472c",
        "title": "",
    },
    {
        "id": "catppuccin",
        "name": ("Catppuccin Mocha", "Catppuccin Mocha"),
        "desc": ("Les couleurs Catppuccin (variante Mocha, accent mauve), la liste dans un panneau à gauche.",
                 "Catppuccin colours (Mocha flavour, mauve accent), the list in a panel on the left."),
        "bg": ("glow", (17, 17, 27), (30, 30, 46), [((0.85, 0.75), (203, 166, 247), 0.35),
                                                  ((0.65, 0.1), (137, 180, 250), 0.25)]),
        "layout": "left",
        "menu": ((30, 30, 46, 235), (69, 71, 90, 255), 14),
        "select": ((203, 166, 247, 240), (180, 190, 254, 255), 10),
        "text": "#cdd6f4", "selected": "#11111b", "muted": "#a6adc8", "accent": "#cba6f7",
        "title": "",
    },
    {
        "id": "fjord",
        "name": ("Fjord", "Fjord"),
        "desc": ("Gris-bleu glacé, sans cadre : une large liste aérée et une sélection soulignée.",
                 "Icy blue-grey, frameless: a wide airy list and an underlined selection."),
        "bg": ("gradient", (46, 52, 64), (67, 76, 94)),
        "layout": "wide",
        "menu": None,
        "select": ((136, 192, 208, 60), (136, 192, 208, 255), 4),
        "text": "#d8dee9", "selected": "#eceff4", "muted": "#a3adbd", "accent": "#88c0d0",
        "title": "",
    },
    {
        "id": "phosphore",
        "name": ("Phosphore", "Phosphor"),
        "desc": ("Écran rétro : fond noir à lignes, texte vert, cadres carrés et nets.",
                 "Retro screen: black lined background, green text, sharp square frames."),
        "bg": ("scanlines", (4, 10, 6), (8, 22, 12)),
        "layout": "center",
        "menu": ((0, 0, 0, 210), (60, 220, 110, 255), 0),
        "select": ((40, 170, 80, 255), (120, 255, 160, 255), 0),
        "text": "#62e08a", "selected": "#021006", "muted": "#3fa463", "accent": "#7dffa8",
        "title": "",
    },
]
BLANK = {
    "id": "blank",
    "name": ("Partir de zéro", "Start from scratch"),
    "desc": ("Un thème vide : fond uni, texte simple, aucune image. Tu ajoutes chaque élément toi-même.",
             "An empty theme: plain background, simple text, no picture. You add each element yourself."),
}
PRESET_IDS = [p["id"] for p in PRESETS] + [BLANK["id"]]


def preset(pid: str) -> Optional[dict]:
    return next((p for p in PRESETS + [BLANK] if p["id"] == pid), None)


# ── pictures ─────────────────────────────────────────────────────────────────────

def _png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _vgradient(W, H, top, bottom):
    from PIL import Image
    col = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / max(1, H - 1)
        col.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return col.resize((W, H))


def background(spec, W: int, H: int) -> bytes:
    """The desktop picture of a preset, drawn at the screen size."""
    from PIL import Image, ImageDraw, ImageFilter
    kind = spec[0]
    if kind == "gradient":
        im = _vgradient(W, H, spec[1], spec[2])
        # a faint diagonal sheen
        sheen = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sheen).polygon([(0, int(H * 0.15)), (W, int(H * 0.55)), (W, int(H * 0.7)), (0, int(H * 0.3))],
                                      fill=18)
        im.paste(Image.new("RGB", (W, H), (255, 255, 255)), (0, 0), sheen.filter(ImageFilter.GaussianBlur(W // 30)))
        return _png(im)
    if kind == "glow":
        im = _vgradient(W, H, spec[1], spec[2]).convert("RGBA")
        small = Image.new("RGBA", (W // 8, H // 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(small)
        for (cx, cy), colour, strength in spec[3]:
            r = int(min(W, H) / 8 * 0.55)
            x, y = int(cx * W / 8), int(cy * H / 8)
            d.ellipse((x - r, y - r, x + r, y + r), fill=colour + (int(255 * strength),))
        glow = small.filter(ImageFilter.GaussianBlur(max(4, W // 90))).resize((W, H), Image.BICUBIC)
        im.alpha_composite(glow)
        return _png(im.convert("RGB"))
    if kind == "dunes":
        im = _vgradient(W, H, spec[1], spec[2]).convert("RGBA")
        for i, colour in enumerate(spec[3]):
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            base = H * (0.62 + 0.11 * i)
            pts = [(0, H)]
            for x in range(0, W + 1, max(1, W // 64)):
                pts.append((x, base + math.sin(x / W * math.pi * (1.4 + i * 0.5) + i) * H * 0.05))
            pts.append((W, H))
            ImageDraw.Draw(layer).polygon(pts, fill=colour + (170,))
            im.alpha_composite(layer)
        return _png(im.convert("RGB"))
    if kind == "scanlines":
        im = _vgradient(W, H, spec[1], spec[2])
        d = ImageDraw.Draw(im)
        for y in range(0, H, 4):
            d.line((0, y, W, y), fill=(0, 0, 0))
        vignette = Image.new("L", (W, H), 0)
        ImageDraw.Draw(vignette).ellipse((-W // 4, -H // 4, W + W // 4, H + H // 4), fill=255)
        vignette = vignette.filter(ImageFilter.GaussianBlur(W // 12))
        return _png(Image.composite(im, Image.new("RGB", (W, H), (0, 0, 0)), vignette))
    raise ValueError(kind)


def _box(fill, outline, radius, size, width=2):
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    r = min(radius, (min(w, h) - 1) // 2)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=fill,
                                         outline=outline, width=width if outline else 0)
    return im


def _underline(fill, outline, size):
    """Fjord's selection: a faint band with an accent line underneath."""
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 4), fill=fill)
    d.rectangle((0, h - 3, w - 1, h - 1), fill=outline)
    return im


def _cut(im, border, pattern, parts=NINE) -> dict:
    w, h = im.size
    b = max(1, min(border, (min(w, h) - 1) // 2))
    ys = (0, b, h - b, h)
    pieces = {}
    if tuple(parts) == VSLICE:
        for i, p in enumerate(VSLICE):
            pieces[p] = im.crop((0, ys[i], w, ys[i + 1]))
    else:
        xs = (0, b, w - b, w)
        for r, row in enumerate((("nw", "n", "ne"), ("w", "c", "e"), ("sw", "s", "se"))):
            for c, part in enumerate(row):
                pieces[part] = im.crop((xs[c], ys[r], xs[c + 1], ys[r + 1]))
    return {name: _png(pieces[p]) for p, name in zip(parts, pattern_files(pattern, parts))}


def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# ── theme ────────────────────────────────────────────────────────────────────────

_LAYOUTS = {
    #          left   top   width height  timeout bar (left, top, width)   hotkeys top
    "center": ("27%", "24%", "46%", "58%", ("30%", "86%", "40%"), "92%"),
    "left":   ("6%", "16%", "38%", "70%", ("6%", "89%", "38%"), "94%"),
    "wide":   ("12%", "20%", "76%", "62%", ("12%", "87%", "76%"), "93%"),
}


def _blank_text() -> str:
    return """# Theme started from scratch with VentoyIsoUpdater
desktop-color: "#101418"
title-text: ""

+ boot_menu {
  left = 25%
  top = 25%
  width = 50%
  height = 55%
  item_font = "{font}"
  item_color = "#c8ccd2"
  selected_item_color = "#ffffff"
  item_height = 34
  item_spacing = 6
  item_padding = 12
  icon_width = 32
  icon_height = 32
  item_icon_space = 10
}

+ progress_bar {
  id = "__timeout__"
  text = "@TIMEOUT_NOTIFICATION_SHORT@"
  text_color = "#8a9099"
  font = "{font}"
  left = 30%
  top = 86%
  width = 40%
  height = 14
  fg_color = "#5c6670"
  bg_color = "#1c2228"
}

+ hbox {
  left = 15%
  top = 93%
  width = 70%
  height = 24
  + label { text = "@VTOY_HOTKEY_TIP@" color = "#8a9099" font = "{font}" }
}
""".replace("{font}", FONT)


def build(pid: str, W: int = 1920, H: int = 1080) -> tuple[str, dict]:
    """(theme.txt, {file name: bytes}) of a preset, pictures drawn for W×H."""
    p = preset(pid)
    if p is None:
        raise KeyError(pid)
    if pid == "blank":
        return _blank_text(), {}
    files: dict = {"background.png": background(p["bg"], W, H)}
    left, top, width, height, (bl, bt, bw), ht = _LAYOUTS[p["layout"]]
    ih = 40 if p["layout"] != "wide" else 44     # item_height, the selection's height

    lines = [
        "# %s — theme made by VentoyIsoUpdater" % p["name"][1],
        'desktop-image: "background.png"',
        'desktop-color: "#%02x%02x%02x"' % p["bg"][1],
        'title-text: "%s"' % p["title"],
        'title-font: "%s"' % FONT,
        'title-color: "%s"' % p["accent"],
        'message-font: "%s"' % FONT,
        'message-color: "%s"' % p["muted"],
        'terminal-font: "%s"' % FONT,
        'terminal-box: "terminal_box_*.png"',
        "",
        "+ boot_menu {",
        "  left = %s" % left, "  top = %s" % top, "  width = %s" % width, "  height = %s" % height,
        '  item_font = "%s"' % FONT,
        '  item_color = "%s"' % p["text"],
        '  selected_item_color = "%s"' % p["selected"],
        "  item_height = %d" % ih,
        "  item_spacing = %d" % (6 if p["layout"] != "wide" else 10),
        "  item_padding = 14",
        "  icon_width = 32", "  icon_height = 32", "  item_icon_space = 12",
        '  selected_item_pixmap_style = "select_*.png"',
        "  scrollbar = true", "  scrollbar_width = 10",
        '  scrollbar_frame = "scroll_frame_*.png"',
        '  scrollbar_thumb = "scroll_thumb_*.png"',
    ]
    if p["menu"] is not None:
        lines.insert(len(lines) - 4, '  menu_pixmap_style = "menu_*.png"')
        fill, outline, radius = p["menu"]
        files.update(_cut(_box(fill, outline, radius, (64, 64)), max(radius, 8), "menu_*.png"))
    lines += ["}", ""]

    # drawn at the line's exact height: see grub_theme.selection_pieces
    fill, outline, radius = p["select"]
    sel = _underline(fill, outline, (48, ih)) if p["layout"] == "wide" else _box(fill, outline, radius, (48, ih))
    pieces = selection_pieces(sel, max(radius, 6))
    files.update({name: _png(pieces[part]) for part, name in zip(NINE, pattern_files("select_*.png", NINE))})

    acc = _rgb(p["accent"])
    muted = _rgb(p["muted"])
    files.update(_cut(_box(muted + (40,), muted + (110,), 5, (10, 30), 1), 5, "scroll_frame_*.png", VSLICE))
    files.update(_cut(_box(acc + (200,), acc + (255,), 5, (10, 30), 1), 5, "scroll_thumb_*.png", VSLICE))
    files.update(_cut(_box(muted + (60,), muted + (130,), 6, (24, 14), 1), 6, "progress_bar_*.png"))
    files.update(_cut(_box(acc + (230,), acc + (255,), 6, (24, 14), 1), 6, "progress_highlight_*.png"))
    term_fill = (0, 0, 0, 235) if pid == "phosphore" else (p["menu"] or ((20, 24, 30, 235), None, 8))[0][:3] + (240,)
    files.update(_cut(_box(term_fill, acc + (200,), 8, (32, 32)), 8, "terminal_box_*.png"))

    lines += [
        "+ progress_bar {",
        '  id = "__timeout__"',
        '  text = "@TIMEOUT_NOTIFICATION_SHORT@"',
        '  text_color = "%s"' % p["muted"],
        '  font = "%s"' % FONT,
        "  left = %s" % bl, "  top = %s" % bt, "  width = %s" % bw, "  height = 14",
        '  bar_style = "progress_bar_*.png"',
        '  highlight_style = "progress_highlight_*.png"',
        "}",
        "",
        "+ hbox {",
        "  left = 10%", "  top = %s" % ht, "  width = 80%", "  height = 24", '  align = "center"',
        '  + label { text = "@VTOY_HOTKEY_TIP@" color = "%s" font = "%s" }' % (p["muted"], FONT),
        "}",
        "",
    ]
    return "\n".join(lines), files


def preview(pid: str, items, out_w: int = 480, W: int = 1920, H: int = 1080, theme_dir: str = ""):
    """A PIL picture of the preset's menu (the gallery's thumbnails).
    `theme_dir`: the drive's theme folder, for the systems' icons."""
    from core import grub_theme as gt
    text, files = build(pid, W, H)
    return gt.render(gt.ThemeDoc(text), theme_dir, W, H, items, selected=1 if len(items) > 1 else 0,
                     overlay=files, out_w=out_w)
