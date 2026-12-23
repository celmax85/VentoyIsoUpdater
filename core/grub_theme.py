"""
GRUB2 theme files (ventoy/theme/theme.txt) for the "Menu de démarrage"
editor: lossless reading/editing, the theme's elements and their files,
screen layout, a preview rendered with Pillow, 9-slice cutting, .ttf → .pf2
conversion (grub-mkfont), zip import/export.

theme.txt syntax (GRUB gfxmenu):
    global-property: value                 # one per line
    + component_type {                     # boxes, may be nested
        property = value                   # value: "quoted" or bare token
        + label { text = "..." color = "red" }
    }
Editing never re-generates the file: each change replaces the text of one
value (or inserts one line), so comments, order and odd spacing stay.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from typing import Optional

# ──────────────────────────────────────────────────────────────────────────────
#  Parsing
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class Prop:
    key: str
    value: str          # unquoted
    quoted: bool
    start: int          # span of the value in the source (quotes included)
    end: int
    line_start: int     # start of the "key" token


@dataclass
class Component:
    type: str
    start: int                       # position of "+"
    open_brace: int
    close_brace: int                 # position of "}" (-1 if unterminated)
    props: list = field(default_factory=list)
    children: list = field(default_factory=list)
    parent: Optional["Component"] = None

    def get(self, key, default=None):
        for p in self.props:
            if p.key == key:
                return p.value
        return default

    def prop(self, key) -> Optional[Prop]:
        return next((p for p in self.props if p.key == key), None)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|#[^\n]*|\n|[{}]|[^\s{}"#]+|[ \t\r]+')


def _tokens(text):
    for m in _TOKEN.finditer(text):
        tok = m.group(0)
        if tok[0] in " \t\r" or tok[0] == "#":
            continue
        yield tok, m.start(), m.end()


def _unquote(tok: str) -> tuple[str, bool]:
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        return tok[1:-1].replace('\\"', '"'), True
    return tok, False


class ThemeDoc:
    """A parsed theme.txt; edits return nothing and update `text`."""

    def __init__(self, text: str = ""):
        self.text = text
        self._parse()

    # -- parsing ------------------------------------------------------------------------
    def _parse(self):
        self.generation = getattr(self, "generation", -1) + 1
        self.globals: list[Prop] = []
        self.components: list[Component] = []
        toks = list(_tokens(self.text))
        i, stack = 0, []
        self._count = 0
        while i < len(toks):
            tok, s, e = toks[i]
            if tok == "\n":
                i += 1
                continue
            if tok == "+":
                # "+ type {"  (type may be glued to "{": "+ hbox{")
                j = i + 1
                while j < len(toks) and toks[j][0] == "\n":
                    j += 1
                if j >= len(toks):
                    break
                ctype = toks[j][0]
                k = j + 1
                while k < len(toks) and toks[k][0] == "\n":
                    k += 1
                if k < len(toks) and toks[k][0] == "{":
                    comp = Component(ctype, s, toks[k][1], -1, parent=stack[-1] if stack else None)
                    comp.generation, comp.index = self.generation, self._count
                    self._count += 1
                    (stack[-1].children if stack else self.components).append(comp)
                    stack.append(comp)
                    i = k + 1
                    continue
                i = j + 1
                continue
            if tok == "}":
                if stack:
                    stack.pop().close_brace = s
                i += 1
                continue
            if tok == "{":
                i += 1
                continue
            if stack:
                # key = value   (also "key= value", "key =value", "key=value")
                key, rest = tok, None
                if "=" in tok and not tok.startswith("="):
                    key, rest = tok.split("=", 1)
                j = i + 1
                if rest is None:
                    if j < len(toks) and toks[j][0].startswith("="):
                        eq = toks[j]
                        rest = eq[0][1:]
                        j += 1
                        if rest:
                            vtok, vs, ve = rest, eq[1] + 1, eq[2]
                        else:
                            if j >= len(toks) or toks[j][0] in ("\n", "{", "}"):
                                i = j
                                continue
                            vtok, vs, ve = toks[j]
                            j += 1
                    else:
                        i += 1
                        continue
                else:
                    if rest:
                        vtok, vs, ve = rest, s + len(key) + 1, e
                    else:
                        if j >= len(toks) or toks[j][0] in ("\n", "{", "}"):
                            i = j
                            continue
                        vtok, vs, ve = toks[j]
                        j += 1
                value, quoted = _unquote(vtok)
                stack[-1].props.append(Prop(key.strip(), value, quoted, vs, ve, s))
                i = j
                continue
            # global "key: value" (value = rest of the line, quoted or not)
            if ":" in tok:
                key, after = tok.split(":", 1)
                line_end = self.text.find("\n", s)
                line_end = len(self.text) if line_end < 0 else line_end
                vs = s + len(key) + 1
                raw = self.text[vs:line_end]
                lead = len(raw) - len(raw.lstrip())
                raw = raw.strip()
                if "#" in raw and not raw.startswith('"'):
                    raw = raw.split("#", 1)[0].rstrip()
                vs += lead
                value, quoted = _unquote(raw)
                self.globals.append(Prop(key.strip(), value, quoted, vs, vs + len(raw), s))
                while i < len(toks) and toks[i][1] < line_end:
                    i += 1
                continue
            i += 1

    # -- queries ------------------------------------------------------------------------
    def get_global(self, key, default=None):
        p = self.global_prop(key)
        return p.value if p else default

    def global_prop(self, key) -> Optional[Prop]:
        return next((p for p in self.globals if p.key == key), None)

    def all_components(self):
        for c in self.components:
            yield from c.walk()

    def find(self, ctype: str, **match) -> Optional[Component]:
        for c in self.all_components():
            if c.type == ctype and all(c.get(k) == v for k, v in match.items()):
                return c
        return None

    def find_label(self, text: str) -> Optional[Component]:
        return next((c for c in self.all_components() if c.type == "label" and c.get("text") == text), None)

    # -- edits --------------------------------------------------------------------------
    @staticmethod
    def _fmt(value, quoted: bool) -> str:
        value = str(value)
        return '"%s"' % value.replace('"', '\\"') if quoted else value

    def _replace(self, start, end, new):
        self.text = self.text[:start] + new + self.text[end:]
        self._parse()

    def set_global(self, key: str, value, quoted: bool = True):
        p = self.global_prop(key)
        if p is not None:
            if p.value == str(value):
                return
            self._replace(p.start, p.end, self._fmt(value, p.quoted or quoted))
            return
        line = "%s: %s\n" % (key, self._fmt(value, quoted))
        # after the last global line, else at the top
        if self.globals:
            last = max(self.globals, key=lambda g: g.end)
            pos = self.text.find("\n", last.end)
            pos = len(self.text) if pos < 0 else pos + 1
            if pos == len(self.text) and not self.text.endswith("\n"):
                line = "\n" + line
        else:
            pos = 0
        self._replace(pos, pos, line)

    def remove_global(self, key: str):
        p = self.global_prop(key)
        if p is None:
            return
        end = self.text.find("\n", p.end)
        self._replace(p.line_start, len(self.text) if end < 0 else end + 1, "")

    def fresh(self, comp: Component) -> Component:
        """The same component in the current parse (positions move with
        every edit; components keep their order)."""
        if getattr(comp, "generation", None) == self.generation:
            return comp
        return list(self.all_components())[comp.index]

    def set_prop(self, comp: Component, key: str, value, quoted: bool = True):
        comp = self.fresh(comp)
        p = comp.prop(key)
        if p is not None:
            if p.value == str(value):
                return
            self._replace(p.start, p.end, self._fmt(value, p.quoted or (quoted and not _is_bare(value))))
            return
        if comp.close_brace < 0:
            return
        q = quoted and not _is_bare(value)
        # same indentation as the other properties, one per line
        line_start = self.text.rfind("\n", 0, comp.close_brace) + 1
        single_line = line_start <= comp.open_brace
        if single_line:
            ins = ' %s = %s ' % (key, self._fmt(value, q))
            self._replace(comp.close_brace, comp.close_brace, ins)
            return
        indent = "  "
        if comp.props:
            ls = self.text.rfind("\n", 0, comp.props[-1].line_start) + 1
            indent = self.text[ls:comp.props[-1].line_start]
        self._replace(line_start, line_start, "%s%s = %s\n" % (indent, key, self._fmt(value, q)))

    def add_component(self, ctype: str, props: list[tuple[str, str]]) -> Component:
        body = "".join("  %s = %s\n" % (k, self._fmt(v, not _is_bare(v))) for k, v in props)
        sep = "" if not self.text or self.text.endswith("\n\n") else ("\n" if self.text.endswith("\n") else "\n\n")
        self.text += "%s+ %s {\n%s}\n" % (sep, ctype, body)
        self._parse()
        return self.components[-1]

    # helpers used by the editor: the element's component, created on demand
    def boot_menu(self, create=False) -> Optional[Component]:
        c = self.find("boot_menu")
        if c is None and create:
            c = self.add_component("boot_menu", [("left", "15%"), ("top", "20%"), ("width", "70%"),
                                                  ("height", "60%")])
        return c

    def timeout_bar(self, create=False) -> Optional[Component]:
        c = self.find("progress_bar", id="__timeout__")
        if c is None and create:
            c = self.add_component("progress_bar", [("id", "__timeout__"), ("left", "20%"), ("top", "85%"),
                                                    ("width", "60%"), ("height", "20"),
                                                    ("text", "@TIMEOUT_NOTIFICATION_SHORT@")])
        return c


def _is_bare(value) -> bool:
    """Numbers, positions ("30%+10") and booleans are written without quotes."""
    v = str(value)
    return bool(re.fullmatch(r"-?\d+(\.\d+)?%?([+-]\d+)?|true|false", v))


# ──────────────────────────────────────────────────────────────────────────────
#  Values
# ──────────────────────────────────────────────────────────────────────────────

_NAMED_COLORS = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0),
    "blue": (0, 0, 255), "yellow": (255, 255, 0), "cyan": (0, 255, 255), "magenta": (255, 0, 255),
    "gray": (128, 128, 128), "grey": (128, 128, 128), "orange": (255, 165, 0),
    "brown": (165, 42, 42), "light-gray": (211, 211, 211), "dark-gray": (169, 169, 169),
}


def parse_color(value, default=(255, 255, 255)) -> tuple:
    """"#rgb", "#rrggbb", "#rrggbbaa", "r, g, b" or a name → (r, g, b[, a])."""
    v = (value or "").strip().lower()
    if not v:
        return default
    if v in _NAMED_COLORS:
        return _NAMED_COLORS[v]
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in range(0, len(h), 2))
    parts = re.findall(r"\d+", v)
    if len(parts) in (3, 4):
        return tuple(min(255, int(p)) for p in parts)
    return default


def color_hex(value, default="#ffffff") -> str:
    c = parse_color(value, None)
    return default if c is None else "#%02x%02x%02x" % c[:3]


def parse_pos(value, total: int, default: int = 0) -> int:
    """GRUB coordinates: "30%", "30%+10", "95%-25", "120"."""
    v = (str(value) if value is not None else "").replace(" ", "")
    if not v:
        return default
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)%([+-]\d+)?|(-?\d+)", v)
    if not m:
        return default
    if m.group(3) is not None:
        return int(m.group(3))
    return int(round(float(m.group(1)) * total / 100)) + int(m.group(2) or 0)


def parse_font(value) -> tuple[str, str, int]:
    """"Inter Bold 32" → ("Inter", "Bold", 32); unknown parts get defaults."""
    parts = (value or "").split()
    size = 16
    if parts and parts[-1].isdigit():
        size = int(parts.pop())
    style = "Regular"
    if parts and parts[-1].lower() in ("bold", "regular", "italic", "medium", "light", "semibold"):
        style = parts.pop().capitalize()
    return (" ".join(parts) or "Unifont"), style, size


def pattern_files(pattern: str, parts=("nw", "n", "ne", "w", "c", "e", "sw", "s", "se")) -> list[str]:
    """"menu_*.png" → ["menu_nw.png", … "menu_se.png"]; [] without "*"."""
    if not pattern or "*" not in pattern or pattern.strip() == "*":
        return []
    return [pattern.replace("*", p, 1) for p in parts]


# ──────────────────────────────────────────────────────────────────────────────
#  The theme's elements (what the editor lists)
# ──────────────────────────────────────────────────────────────────────────────

NINE = ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se")
VSLICE = ("n", "c", "s")
HOTKEY_TIP = "@VTOY_HOTKEY_TIP@"
HOTKEY_TEXT = "F1:Help  F2:Browse  F3:TreeView  F4:Localboot  F5:Tools  F6:ExMenu"

# id, icon, scope ("global" | "boot_menu" | "timeout" | "hotkey" | "fonts" | "icons"),
# props: (key, kind, label_fr, label_en); kinds: color, int, text, font, pos, file, pattern
ELEMENTS = [
    {"id": "background", "icon": "image", "scope": "global",
     "label": ("Fond d'écran", "Background"),
     "desc": ("L'image affichée derrière tout le menu. Idéalement à la taille de l'écran.",
              "The picture shown behind the whole menu. Ideally the size of the screen."),
     "key": "desktop-image",
     "props": [("desktop-image", "file", "Image", "Image"),
               ("desktop-color", "color", "Couleur de secours", "Fallback colour")]},
    {"id": "title", "icon": "text", "scope": "global",
     "label": ("Titre", "Title"),
     "desc": ("Le texte tout en haut de l'écran.", "The text at the very top of the screen."),
     "key": "title-text",
     "props": [("title-text", "text", "Texte", "Text"), ("title-font", "font", "Police", "Font"),
               ("title-color", "color", "Couleur", "Colour")]},
    {"id": "menu", "icon": "layers", "scope": "boot_menu", "nine": "menu_pixmap_style",
     "label": ("Cadre du menu", "Menu frame"),
     "desc": ("Le cadre autour de la liste. Il est fait de 9 morceaux d'image : 4 coins, 4 bords et le "
              "centre, pour s'adapter à toutes les tailles.",
              "The frame around the list, made of 9 image pieces: 4 corners, 4 edges and the centre, "
              "so it fits any size."),
     "key": "menu_pixmap_style",
     "props": [("left", "pos", "Gauche", "Left"), ("top", "pos", "Haut", "Top"),
               ("width", "pos", "Largeur", "Width"), ("height", "pos", "Hauteur", "Height")]},
    {"id": "selection", "icon": "check", "scope": "boot_menu", "nine": "selected_item_pixmap_style",
     "label": ("Élément sélectionné", "Selected item"),
     "desc": ("Le surlignage de la ligne choisie. Souvent seulement le centre et les deux côtés suffisent.",
              "The highlight of the chosen line. Often the centre and both sides are enough."),
     "key": "selected_item_pixmap_style",
     "props": [("selected_item_color", "color", "Texte sélectionné", "Selected text"),
               ("item_color", "color", "Texte normal", "Normal text"),
               ("item_font", "font", "Police", "Font"),
               ("item_height", "int", "Hauteur d'une ligne", "Line height"),
               ("item_spacing", "int", "Espacement", "Spacing")]},
    {"id": "icons", "icon": "grid", "scope": "icons",
     "label": ("Icônes des systèmes", "System icons"),
     "desc": ("Le petit logo à gauche de chaque ISO. Un fichier par type de système, dans le dossier icons/.",
              "The small logo left of each ISO. One file per kind of system, in the icons/ folder."),
     "key": "icons/",
     "props": [("icon_width", "int", "Largeur", "Width"), ("icon_height", "int", "Hauteur", "Height"),
               ("item_icon_space", "int", "Écart avec le texte", "Gap to the text")]},
    {"id": "scrollbar", "icon": "list", "scope": "boot_menu",
     "label": ("Barre de défilement", "Scrollbar"),
     "desc": ("Apparaît quand il y a plus d'ISO que de place. Un cadre et un curseur, en 3 morceaux chacun.",
              "Shows when there are more ISOs than room. A frame and a thumb, 3 pieces each."),
     "key": "scrollbar_frame / scrollbar_thumb",
     "props": [("scrollbar_width", "int", "Largeur", "Width")]},
    {"id": "countdown", "icon": "gauge", "scope": "timeout",
     "label": ("Compte à rebours", "Countdown"),
     "desc": ("La barre qui se vide avant de démarrer tout seul sur l'élément choisi.",
              "The bar that empties before booting the chosen item on its own."),
     "key": "progress_bar __timeout__",
     "props": [("text_color", "color", "Couleur du texte", "Text colour"),
               ("fg_color", "color", "Couleur de la barre", "Bar colour"),
               ("left", "pos", "Gauche", "Left"), ("top", "pos", "Haut", "Top"),
               ("width", "pos", "Largeur", "Width")]},
    {"id": "hotkeys", "icon": "keyboard", "scope": "hotkey",
     "label": ("Raccourcis Ventoy", "Ventoy hotkeys"),
     "desc": ("La ligne F1, F2… propre à Ventoy, en bas de l'écran.",
              "Ventoy's F1, F2… line at the bottom of the screen."),
     "key": "label @VTOY_HOTKEY_TIP@",
     "props": [("color", "color", "Couleur", "Colour"), ("font", "font", "Police", "Font")]},
    {"id": "fonts", "icon": "text", "scope": "fonts",
     "label": ("Polices", "Fonts"),
     "desc": ("GRUB n'utilise que des polices .pf2. Glisse un .ttf, on le convertit pour toi.",
              "GRUB only uses .pf2 fonts. Drop a .ttf, we convert it for you."),
     "key": "fonts (ventoy.json)", "props": []},
    {"id": "terminal", "icon": "code", "scope": "global", "nine": "terminal-box",
     "label": ("Boîte du terminal", "Terminal box"),
     "desc": ("Le cadre de la console GRUB (touche C). Rarement vu, 9 morceaux comme le menu.",
              "The frame of the GRUB console (C key). Rarely seen, 9 pieces like the menu."),
     "key": "terminal-box",
     "props": [("terminal-font", "font", "Police", "Font")]},
]
ELEMENT_IDS = [e["id"] for e in ELEMENTS]
DEFAULT_PATTERNS = {"menu_pixmap_style": "menu_*.png", "selected_item_pixmap_style": "select_*.png",
                    "terminal-box": "terminal_box_*.png"}


def element(eid: str) -> dict:
    return next(e for e in ELEMENTS if e["id"] == eid)


def scope_component(doc: ThemeDoc, scope: str, create=False) -> Optional[Component]:
    if scope in ("boot_menu", "icons"):
        return doc.boot_menu(create)
    if scope == "timeout":
        return doc.timeout_bar(create)
    if scope == "hotkey":
        c = doc.find_label(HOTKEY_TIP)
        if c is None and create:
            hb = doc.add_component("hbox", [("left", "20%"), ("top", "93%"), ("width", "60%"),
                                            ("height", "25")])
            doc.text = doc.text[:hb.close_brace] + '  + label {text = "%s" color = "#cccccc" align = "center"}\n' \
                % HOTKEY_TIP + doc.text[hb.close_brace:]
            doc._parse()
            c = doc.find_label(HOTKEY_TIP)
        return c
    return None


def get_value(doc: ThemeDoc, eid: str, key: str):
    scope = element(eid)["scope"]
    if scope == "global":
        return doc.get_global(key)
    comp = scope_component(doc, scope)
    return comp.get(key) if comp else None


def set_value(doc: ThemeDoc, eid: str, key: str, value):
    scope = element(eid)["scope"]
    if scope == "global":
        doc.set_global(key, value, quoted=not _is_bare(value))
        return
    comp = scope_component(doc, scope, create=True)
    if comp is not None:
        doc.set_prop(comp, key, value)


def element_files(doc: ThemeDoc, eid: str, icon_classes=()) -> list[tuple[str, str]]:
    """(file name, short label) the element uses or expects."""
    e = element(eid)
    if e.get("nine"):
        key = e["nine"]
        pattern = (doc.get_global(key) if e["scope"] == "global" else
                   (doc.boot_menu().get(key) if doc.boot_menu() else None))
        # no style = GRUB draws no picture there (a frameless menu): nothing is missing
        return list(zip(pattern_files(pattern), NINE)) if pattern else []
    if eid == "background":
        img = doc.get_global("desktop-image")
        return [(img, "")] if img else []
    if eid == "scrollbar":
        bm = doc.boot_menu()
        out = []
        for key in ("scrollbar_frame", "scrollbar_thumb"):
            pat = bm.get(key) if bm else None
            if pat:
                out += list(zip(pattern_files(pat, VSLICE), VSLICE))
        return out
    if eid == "countdown":
        bar = doc.timeout_bar()
        out = []
        for key in ("bar_style", "highlight_style"):
            pat = bar.get(key) if bar else None
            if pat and pat.strip() != "*":
                out += list(zip(pattern_files(pat), NINE))
        return out
    if eid == "icons":
        return [("icons/%s.png" % c, c) for c in icon_classes]
    return []


def element_status(doc: ThemeDoc, theme_dir: str, eid: str, exists=os.path.isfile,
                   icon_classes=(), fonts=()) -> tuple[str, int]:
    """("complete" | "missing" | "optional", number missing)."""
    files = element_files(doc, eid, icon_classes)
    if eid == "fonts":
        missing = sum(1 for f in fonts if not exists(f))
        return ("missing", missing) if missing else ("complete" if fonts else "optional", 0)
    if not files:
        used = any(get_value(doc, eid, k) for k, *_ in element(eid)["props"]) or (
            eid == "menu" and doc.boot_menu() is not None) or (eid == "countdown" and doc.timeout_bar())
        return ("complete" if used else "optional", 0)
    missing = sum(1 for name, _ in files if not exists(os.path.join(theme_dir, name)))
    if eid == "selection" and missing < len(files) and exists(os.path.join(theme_dir, dict(
            (short, name) for name, short in files).get("c", ""))):
        return "complete", 0     # the centre (and often both sides) is enough for a line highlight
    if eid in ("terminal", "countdown", "selection") and missing == len(files) and not (
            eid == "selection" and doc.boot_menu() and doc.boot_menu().get("selected_item_pixmap_style")):
        return "optional", 0
    return ("missing", missing) if missing else ("complete", 0)


def element_code(doc: ThemeDoc, eid: str) -> str:
    """The theme.txt lines of the element ("Voir dans theme.txt")."""
    e = element(eid)
    if e["scope"] == "global":
        keys = {k for k, *_ in e["props"]} | ({e["nine"]} if e.get("nine") else set())
        lines = [doc.text[p.line_start:p.end] for p in doc.globals if p.key in keys]
        return "\n".join(lines)
    comp = scope_component(doc, e["scope"])
    if comp is None:
        return ""
    if e["scope"] == "hotkey" and comp.parent is not None:
        comp = comp.parent
    end = comp.close_brace + 1 if comp.close_brace >= 0 else len(doc.text)
    return doc.text[comp.start:end]


# ──────────────────────────────────────────────────────────────────────────────
#  Layout and preview
# ──────────────────────────────────────────────────────────────────────────────

MENU_DEFAULTS = {"item_height": 42, "item_padding": 14, "item_spacing": 16, "icon_width": 32,
                 "icon_height": 32, "item_icon_space": 4, "scrollbar_width": 16}


def _int(value, default):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _rect(comp: Component, W, H, default=(0, 0, 0, 0), parent=None):
    px, py, pw, ph = parent or (0, 0, W, H)
    x = parse_pos(comp.get("left"), pw, default[0])
    y = parse_pos(comp.get("top"), ph, default[1])
    w = parse_pos(comp.get("width"), pw, default[2])
    h = parse_pos(comp.get("height"), ph, default[3])
    return px + x, py + y, w, h


def layout(doc: ThemeDoc, W: int, H: int, n_items: int = 6, font_px=None) -> dict:
    """Element id → (x, y, w, h) in screen pixels, plus menu metrics."""
    font_px = font_px or (lambda spec: parse_font(spec)[2])
    out = {"background": (0, 0, W, H)}
    title = doc.get_global("title-text")
    if title and title.strip():
        th = int(font_px(doc.get_global("title-font")) * 1.6)
        out["title"] = (int(W * 0.2), int(H * 0.03), int(W * 0.6), th)
    bm = doc.boot_menu()
    if bm is not None:
        x, y, w, h = _rect(bm, W, H, (int(W * .15), int(H * .2), int(W * .7), int(H * .6)))
        out["menu"] = (x, y, w, h)
        m = {k: _int(bm.get(k), v) for k, v in MENU_DEFAULTS.items()}
        pad = m["item_padding"]
        first = (x + pad, y + pad, w - 2 * pad, m["item_height"])
        out["selection"] = first
        out["icons"] = (x + pad, y + pad, m["icon_width"] + 4,
                        min(h - 2 * pad, n_items * (m["item_height"] + m["item_spacing"])))
        if (bm.get("scrollbar") or "true") != "false":
            out["scrollbar"] = (x + w - pad - m["scrollbar_width"], y + pad, m["scrollbar_width"], h - 2 * pad)
        out["_menu"] = m
    bar = doc.timeout_bar()
    if bar is not None:
        out["countdown"] = _rect(bar, W, H, (int(W * .2), int(H * .85), int(W * .6), 20))
        if out["countdown"][3] <= 0:
            x, y, w, _ = out["countdown"]
            out["countdown"] = (x, y, w, 20)
    lab = doc.find_label(HOTKEY_TIP)
    if lab is not None:
        parent = _rect(lab.parent, W, H, (0, 0, W, 25)) if lab.parent is not None and lab.parent.type != "label" \
            else (0, 0, W, H)
        line_h = int(font_px(lab.get("font")) * 1.5)
        if lab.parent is not None and lab.parent.type != "label":
            r = _rect(lab, W, H, (0, 0, parent[2], parent[3]), parent=parent) if lab.get("left") or lab.get("top") \
                else parent
        else:
            r = _rect(lab, W, H, (0, 0, W, line_h))
        # the tip is wider than its box in Ventoy's sample: GRUB doesn't clip labels
        tw = int(len(HOTKEY_TEXT) * font_px(lab.get("font")) * 0.55)
        out["hotkeys"] = (r[0], r[1], max(r[2], tw), max(min(r[3], line_h * 2), line_h))
    return out


_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")


def _pil_font(spec, scale=1.0):
    from PIL import ImageFont
    family, style, size = parse_font(spec)
    mono = "mono" in family.lower() or family.lower() in ("unifont", "terminus", "dejavu sans mono")
    name = ("JetBrainsMono-Regular.ttf" if mono else
            "Inter-Bold.ttf" if style in ("Bold", "Semibold") else "Inter-Regular.ttf")
    try:
        return ImageFont.truetype(os.path.join(_FONT_DIR, name), max(6, int(size * scale)))
    except OSError:
        return ImageFont.load_default()


def find_file(theme_dir: str, name: str) -> str:
    """The theme file `name` ("icons/ubuntu.png") as GRUB finds it on the
    drive's FAT/exFAT partition: case ignored (icons/Clonezilla.png serves
    class "clonezilla"). "" when absent."""
    if not theme_dir or not name:
        return ""
    path = os.path.join(theme_dir, name)
    if os.path.isfile(path):
        return path
    cur = theme_dir
    for part in name.replace("\\", "/").split("/"):
        try:
            match = next((e for e in os.listdir(cur) if e.lower() == part.lower()), None)
        except OSError:
            return ""
        if match is None:
            return ""
        cur = os.path.join(cur, match)
    return cur if os.path.isfile(cur) else ""


def _load(theme_dir, name, overlay=None):
    from PIL import Image
    if not name:
        return None
    data = (overlay or {}).get(name)
    try:
        if data is not None:
            return Image.open(io.BytesIO(data)).convert("RGBA")
        path = find_file(theme_dir, name)
        if path:
            return Image.open(path).convert("RGBA")
    except Exception:
        return None
    return None


def _nine_images(theme_dir, pattern, overlay=None, parts=NINE) -> dict:
    files = dict(zip(parts, pattern_files(pattern, parts)))
    return {p: _load(theme_dir, f, overlay) for p, f in files.items()}


def _pads(img: dict) -> tuple[int, int, int, int]:
    """(left, right, top, bottom) border of a styled box, as GRUB measures
    it: the widest/tallest piece of each side (missing pieces count 0)."""
    def most(parts, attr):
        return max((getattr(img[p], attr) for p in parts if img.get(p)), default=0)
    return (most(("nw", "w", "sw"), "width"), most(("ne", "e", "se"), "width"),
            most(("nw", "n", "ne"), "height"), most(("sw", "s", "se"), "height"))


def nine_pads(theme_dir, pattern, overlay=None, parts=NINE) -> tuple[int, int, int, int]:
    """(left, right, top, bottom) border of the styled box `pattern`."""
    return _pads(_nine_images(theme_dir, pattern, overlay, parts)) if pattern else (0, 0, 0, 0)


def selection_pieces(im, side: int) -> dict:
    """{part: picture} of a selection highlight `im` drawn at the exact
    item_height. GRUB draws the selected item's box item_height tall PLUS
    its top and bottom pieces, from the top of the line, while lines are
    only item_height + item_spacing apart: thick top/bottom pieces spill
    over the next line. Here they are 1 px and transparent, and the
    rounded ends sit in the left/right pieces, which GRUB stretches to
    item_height (their own height): drawn without distortion, the box
    covers its line and nothing more."""
    from PIL import Image
    w, h = im.size
    b = max(1, min(side, (w - 1) // 2))
    framed = Image.new("RGBA", (w, h + 2), (0, 0, 0, 0))
    framed.alpha_composite(im.convert("RGBA"), (0, 1))
    xs, ys = (0, b, w - b, w), (0, 1, h + 1, h + 2)
    out = {}
    for r, row in enumerate((("nw", "n", "ne"), ("w", "c", "e"), ("sw", "s", "se"))):
        for c, part in enumerate(row):
            out[part] = framed.crop((xs[c], ys[r], xs[c + 1], ys[r + 1]))
    return out


def draw_nine(canvas, theme_dir, pattern, rect, overlay=None, parts=NINE, around=False):
    """Draws a GRUB styled box (9 pieces, any of them may be missing)
    inside rect, or with `around` (GRUB's set_content_size) with rect as
    its content and the borders outside it. Returns the inner rect."""
    from PIL import Image
    img = _nine_images(theme_dir, pattern, overlay, parts)
    x, y, w, h = rect
    lw, rw, th, bh = _pads(img)
    if around:
        x, y, w, h = x - lw, y - th, w + lw + rw, h + th + bh
    cw, ch = max(1, w - lw - rw), max(1, h - th - bh)
    boxes = {"nw": (x, y, lw, th), "n": (x + lw, y, cw, th), "ne": (x + lw + cw, y, rw, th),
             "w": (x, y + th, lw, ch), "c": (x + lw, y + th, cw, ch), "e": (x + lw + cw, y + th, rw, ch),
             "sw": (x, y + th + ch, lw, bh), "s": (x + lw, y + th + ch, cw, bh),
             "se": (x + lw + cw, y + th + ch, rw, bh)}
    for p, im in img.items():
        if im is None:
            continue
        bx, by, bw, bh_ = boxes[p]
        if bw <= 0 or bh_ <= 0:
            continue
        piece = im if (im.width, im.height) == (bw, bh_) else im.resize((bw, bh_), Image.BILINEAR)
        canvas.alpha_composite(piece, (int(bx), int(by)))
    return x + lw, y + th, cw, ch


def render(doc: ThemeDoc, theme_dir: str, W: int, H: int, items=(), selected: int = 0,
           countdown: float = 0.6, overlay=None, countdown_text="8 s", out_w: Optional[int] = None):
    """Approximate rendering of the boot menu. `items` = [(label, icon file)].
    Fonts are drawn with Inter/JetBrains Mono at the theme's sizes (.pf2
    files can't be drawn by Pillow)."""
    from PIL import Image, ImageDraw
    canvas = Image.new("RGBA", (W, H), parse_color(doc.get_global("desktop-color"), (0, 0, 0))[:3] + (255,))
    bg = _load(theme_dir, doc.get_global("desktop-image"), overlay)
    if bg is not None:
        canvas.alpha_composite(bg.resize((W, H), Image.BILINEAR))
    d = ImageDraw.Draw(canvas)
    lay = layout(doc, W, H, len(items))

    title = doc.get_global("title-text")
    if "title" in lay and title:
        x, y, w, h = lay["title"]
        f = _pil_font(doc.get_global("title-font") or "Unifont Regular 24")
        tw = d.textlength(title, font=f)
        d.text((x + (w - tw) / 2, y), title, font=f, fill=parse_color(doc.get_global("title-color"))[:3])

    bm = doc.boot_menu()
    if bm is not None:
        x, y, w, h = lay["menu"]
        m = lay["_menu"]
        draw_nine(canvas, theme_dir, bm.get("menu_pixmap_style") or "", (x, y, w, h), overlay)
        f = _pil_font(bm.get("item_font") or "Unifont Regular 16")
        fs = _pil_font(bm.get("selected_item_font") or bm.get("item_font") or "Unifont Regular 16")
        pad, ih, sp = m["item_padding"], m["item_height"], m["item_spacing"]
        # As GRUB (gfxmenu/gui_list.c): lines are ih + sp apart; the selected
        # line's box is its content (ih tall) plus the box's top and bottom
        # pieces, drawn from the top of the line, and its icon and text move
        # down by the top piece. Thick top/bottom pieces cover the next line.
        sel_style = bm.get("selected_item_pixmap_style") or ""
        s_left, s_right, s_top, s_bottom = nine_pads(theme_dir, sel_style, overlay)
        visible = max(1, (h - 2 * pad + sp - s_top - s_bottom) // max(1, ih + sp))
        sb = "scrollbar" in lay and len(items) > visible
        inner_w = w - 2 * pad - (m["scrollbar_width"] + 4 if sb else 0)
        first = max(0, min(selected - visible + 1, len(items) - visible)) if selected >= visible else 0
        for row, (label, icon) in enumerate(list(items)[first:first + visible]):
            i = first + row
            iy = y + pad + row * (ih + sp)
            if i == selected:
                draw_nine(canvas, theme_dir, sel_style,
                          (x + pad + s_left, iy + s_top, inner_w - s_left - s_right, ih), overlay, around=True)
                iy += s_top
            tx = x + pad + max(4, s_left)
            ic = _load(theme_dir, icon, overlay) if icon else None
            if ic is not None:
                ic = ic.resize((m["icon_width"], m["icon_height"]), Image.BILINEAR)
                canvas.alpha_composite(ic, (int(tx), int(iy + (ih - m["icon_height"]) / 2)))
            tx += m["icon_width"] + m["item_icon_space"]
            font = fs if i == selected else f
            color = bm.get("selected_item_color") if i == selected else bm.get("item_color")
            asc = font.getbbox("Ag")
            d.text((tx, iy + (ih - (asc[3] - asc[1])) / 2 - asc[1]), label, font=font,
                   fill=parse_color(color, (255, 255, 255))[:3])
        if sb:
            sx, sy, sw, sh = lay["scrollbar"]
            frame = bm.get("scrollbar_frame")
            if frame:
                draw_nine(canvas, theme_dir, frame, (sx, sy, sw, sh), overlay, VSLICE)
            th_h = max(12, int(sh * visible / len(items)))
            th_y = sy + int((sh - th_h) * first / max(1, len(items) - visible))
            thumb = bm.get("scrollbar_thumb")
            if thumb:
                files = pattern_files(thumb, VSLICE)
                if any(_load(theme_dir, n, overlay) for n in files):
                    draw_nine(canvas, theme_dir, thumb, (sx, th_y, sw, th_h), overlay, VSLICE)
                else:
                    d.rectangle((sx, th_y, sx + sw, th_y + th_h), fill=(255, 255, 255, 110))
            else:
                d.rectangle((sx, th_y, sx + sw, th_y + th_h), fill=(255, 255, 255, 110))

    bar = doc.timeout_bar()
    if bar is not None:
        x, y, w, h = lay["countdown"]
        style, hl = bar.get("bar_style") or "", bar.get("highlight_style") or ""
        if pattern_files(style):
            draw_nine(canvas, theme_dir, style, (x, y, w, h), overlay)
        elif bar.get("bg_color"):
            d.rectangle((x, y, x + w, y + h), fill=parse_color(bar.get("bg_color"))[:3])
        if pattern_files(hl):
            draw_nine(canvas, theme_dir, hl, (x, y, max(1, int(w * countdown)), h), overlay)
        elif bar.get("fg_color"):
            d.rectangle((x, y, x + int(w * countdown), y + h), fill=parse_color(bar.get("fg_color"))[:3])
        text = bar.get("text") or ""
        if text:
            text = countdown_text if "@TIMEOUT" in text else text
            f = _pil_font(bar.get("font") or "Unifont Regular 16")
            tw = d.textlength(text, font=f)
            d.text((x + (w - tw) / 2, y + 1), text, font=f, fill=parse_color(bar.get("text_color"))[:3])

    lab = doc.find_label(HOTKEY_TIP)
    if lab is not None and "hotkeys" in lay:
        x, y, w, h = lay["hotkeys"]
        f = _pil_font(lab.get("font") or "Unifont Regular 16")
        tw = d.textlength(HOTKEY_TEXT, font=f)
        align = lab.get("align") or "left"
        tx = x + (w - tw) / 2 if align == "center" else x + w - tw if align == "right" else x
        d.text((tx, y), HOTKEY_TEXT, font=f, fill=parse_color(lab.get("color"))[:3])

    out = canvas.convert("RGB")
    if out_w and out_w < W:
        out = out.resize((out_w, int(H * out_w / W)), Image.LANCZOS)
    return out


# ──────────────────────────────────────────────────────────────────────────────
#  Files: 9-slice cutting, fonts, zip
# ──────────────────────────────────────────────────────────────────────────────

def slice_nine(image_bytes: bytes, prefix: str, border: Optional[int] = None) -> dict[str, bytes]:
    """Cuts one picture into the 9 pieces of a GRUB styled box:
    {"<prefix>_nw.png": png bytes, …}. `border` defaults to a quarter of
    the shortest side (at most 32 px)."""
    from PIL import Image
    im = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    w, h = im.size
    b = border if border is not None else min(32, max(1, min(w, h) // 4))
    b = max(1, min(b, (min(w, h) - 1) // 2))
    xs, ys = (0, b, w - b, w), (0, b, h - b, h)
    out = {}
    for r, row in enumerate((("nw", "n", "ne"), ("w", "c", "e"), ("sw", "s", "se"))):
        for c, part in enumerate(row):
            piece = im.crop((xs[c], ys[r], xs[c + 1], ys[r + 1]))
            buf = io.BytesIO()
            piece.save(buf, "PNG")
            out["%s_%s.png" % (prefix, part)] = buf.getvalue()
    return out


# ──────────────────────────────────────────────────────────────────────────────
#  Default pictures: a sober set for whatever the theme expects but lacks
#  ("Installer un jeu par défaut" in the editor)
# ──────────────────────────────────────────────────────────────────────────────

# element / role -> (fill RGBA, outline RGBA, corner radius, picture size, slice border)
DEFAULT_LOOK = {
    "menu":      ((16, 24, 38, 205), (88, 108, 138, 230), 12, (48, 48), 14),
    "terminal":  ((10, 14, 22, 240), (88, 108, 138, 230), 6, (32, 32), 8),
    "selection": ((15, 118, 110, 235), (45, 212, 191, 255), 8, (32, 32), 9),
    "bar":       ((255, 255, 255, 38), (255, 255, 255, 96), 5, (24, 14), 5),
    "highlight": ((20, 184, 166, 235), (94, 234, 212, 255), 5, (24, 14), 5),
    "frame":     ((255, 255, 255, 26), (255, 255, 255, 70), 5, (12, 36), 6),
    "thumb":     ((255, 255, 255, 150), (255, 255, 255, 200), 5, (12, 36), 6),
}


def _png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _box(role: str):
    from PIL import Image, ImageDraw
    fill, outline, radius, (w, h), border = DEFAULT_LOOK[role]
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=min(radius, (min(w, h) - 1) // 2),
                                         fill=fill, outline=outline, width=1)
    return im, border


def _slice(im, border: int, parts) -> dict:
    """Cuts a picture into GRUB pieces: NINE (3x3) or VSLICE (top/middle/bottom)."""
    w, h = im.size
    b = max(1, min(border, (min(w, h) - 1) // 2))
    ys = (0, b, h - b, h)
    if tuple(parts) == VSLICE:
        return {p: im.crop((0, ys[i], w, ys[i + 1])) for i, p in enumerate(VSLICE)}
    xs = (0, b, w - b, w)
    out = {}
    for r, row in enumerate((("nw", "n", "ne"), ("w", "c", "e"), ("sw", "s", "se"))):
        for c, part in enumerate(row):
            out[part] = im.crop((xs[c], ys[r], xs[c + 1], ys[r + 1]))
    return out


def _pieces(role: str, pattern: str, parts=NINE) -> dict[str, bytes]:
    im, border = _box(role)
    pieces = _slice(im, border, parts)
    return {name: _png(pieces[p]) for p, name in zip(parts, pattern_files(pattern, parts))}


def default_icon(cls: str, size: int = 64) -> bytes:
    """A plain icon for a menu class nobody ships a logo for: rounded tile
    with the class's initial."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=size // 5, fill=(15, 118, 110, 255),
                        outline=(94, 234, 212, 255), width=2)
    letter = (cls[:1] or "?").upper()
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(os.path.join(_FONT_DIR, "Inter-Bold.ttf"), int(size * 0.5))
    except OSError:
        from PIL import ImageFont
        f = ImageFont.load_default()
    box = d.textbbox((0, 0), letter, font=f)
    d.text(((size - (box[2] - box[0])) / 2 - box[0], (size - (box[3] - box[1])) / 2 - box[1]),
           letter, font=f, fill=(255, 255, 255, 255))
    return _png(im)


def default_background(W: int = 1920, H: int = 1080) -> bytes:
    """A dark vertical gradient, the size of the screen."""
    from PIL import Image
    top, bottom = (12, 18, 32), (22, 44, 58)
    col = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / max(1, H - 1)
        col.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return _png(col.resize((W, H)))


def default_files(doc: ThemeDoc, eid: str, theme_dir: str, exists=os.path.isfile,
                  icon_classes=(), icon_for=None, screen=(1920, 1080)) -> dict[str, bytes]:
    """{file name relative to the theme folder: png bytes} for every file
    the element expects and that is missing. `icon_for(cls)` may return
    the bytes of a real logo for a menu class (else a plain tile is drawn).
    Fonts can't be made up: {} for "fonts"."""
    def missing(name):
        return bool(name) and not exists(os.path.join(theme_dir, name))

    out: dict[str, bytes] = {}
    e = element(eid)
    if e.get("nine"):
        key = e["nine"]
        pattern = (doc.get_global(key) if e["scope"] == "global" else
                   (doc.boot_menu().get(key) if doc.boot_menu() else None)) or DEFAULT_PATTERNS.get(key, "")
        if eid == "selection":
            bm = doc.boot_menu()
            ih = max(8, _int(bm.get("item_height") if bm else None, MENU_DEFAULTS["item_height"]))
            fill, outline, radius, (w, _), border = DEFAULT_LOOK["selection"]
            from PIL import Image, ImageDraw
            im = Image.new("RGBA", (w, ih), (0, 0, 0, 0))
            ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, ih - 1), radius=min(radius, (min(w, ih) - 1) // 2),
                                                 fill=fill, outline=outline, width=1)
            pieces = selection_pieces(im, border)
            out = {name: _png(pieces[p]) for p, name in zip(NINE, pattern_files(pattern, NINE))}
        else:
            out = _pieces(eid, pattern)
    elif eid == "countdown":
        bar = doc.timeout_bar()
        for key, role in (("bar_style", "bar"), ("highlight_style", "highlight")):
            pat = bar.get(key) if bar else None
            if pat and pat.strip() != "*":
                out.update(_pieces(role, pat))
    elif eid == "scrollbar":
        bm = doc.boot_menu()
        for key, role in (("scrollbar_frame", "frame"), ("scrollbar_thumb", "thumb")):
            pat = bm.get(key) if bm else None
            if pat:
                out.update(_pieces(role, pat, VSLICE))
    elif eid == "background":
        img = doc.get_global("desktop-image")
        if img:
            out[img] = default_background(*screen)
    elif eid == "icons":
        for cls in icon_classes:
            data = icon_for(cls) if icon_for else None
            out["icons/%s.png" % cls] = data or default_icon(cls)
    return {name: data for name, data in out.items() if missing(name)}


def grub_mkfont() -> Optional[str]:
    return shutil.which("grub-mkfont") or shutil.which("grub2-mkfont")


def ttf_to_pf2(ttf_path: str, size: int, out_path: str, tool: Optional[str] = None) -> bool:
    """Converts a TrueType font to GRUB's .pf2 at one size (grub-mkfont)."""
    tool = tool or grub_mkfont()
    if not tool:
        return False
    try:
        res = subprocess.run([tool, "-s", str(int(size)), "-o", out_path, ttf_path],
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0 and os.path.isfile(out_path)


def pf2_name(ttf_path: str, size: int) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", os.path.splitext(os.path.basename(ttf_path))[0].lower()).strip("_")
    return "%s_%d.pf2" % (base or "font", size)


MAX_THEME_ZIP = 200 * 1024 ** 2


def read_theme_zip(zip_path: str) -> dict[str, bytes]:
    """Files of a theme archive, relative to the folder holding theme.txt.
    Rejects paths leaving that folder, and archives without theme.txt."""
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        txt = sorted((n for n in names if os.path.basename(n) == "theme.txt"), key=lambda n: n.count("/"))
        if not txt:
            raise ValueError("no theme.txt in the archive")
        root = os.path.dirname(txt[0])
        total, out = 0, {}
        for n in names:
            if root and not n.startswith(root + "/"):
                continue
            rel = n[len(root) + 1:] if root else n
            norm = os.path.normpath(rel)
            if norm.startswith("..") or os.path.isabs(norm) or "\\" in rel or not norm or norm == ".":
                raise ValueError("unsafe path in the archive: %s" % n)
            info = z.getinfo(n)
            total += info.file_size
            if total > MAX_THEME_ZIP:
                raise ValueError("archive too large")
            out[norm.replace(os.sep, "/")] = z.read(n)
        return out


def write_theme_zip(theme_dir: str, zip_path: str, overlay=None, theme_text: Optional[str] = None) -> int:
    """Exports the theme folder (with unsaved changes) to a zip. Returns
    the number of files."""
    files = {}
    for base, _dirs, names in os.walk(theme_dir):
        for n in names:
            if n.endswith(".bak"):
                continue
            full = os.path.join(base, n)
            files[os.path.relpath(full, theme_dir).replace(os.sep, "/")] = full
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, full in sorted(files.items()):
            if (overlay and rel in overlay) or (theme_text is not None and rel == "theme.txt"):
                continue
            z.write(full, "theme/" + rel)
        for rel, data in sorted((overlay or {}).items()):
            if data is not None:
                z.writestr("theme/" + rel, data)
        if theme_text is not None:
            z.writestr("theme/theme.txt", theme_text)
    return len(set(files) | {k for k, v in (overlay or {}).items() if v is not None} |
               ({"theme.txt"} if theme_text is not None else set()))


def save_theme(theme_dir: str, theme_text: str, files: Optional[dict] = None) -> None:
    """Writes theme.txt and the new/changed files. Every file that gets
    replaced is kept once as "<name>.bak" first."""
    os.makedirs(theme_dir, exist_ok=True)
    root = os.path.realpath(theme_dir)
    todo = dict(files or {})
    todo["theme.txt"] = theme_text.encode("utf-8")
    for rel, data in todo.items():
        path = os.path.realpath(os.path.join(theme_dir, rel))
        if not path.startswith(root + os.sep):
            raise ValueError("path outside the theme folder: %s" % rel)
        if data is None:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                if f.read() == data:
                    continue
            shutil.copy2(path, path + ".bak")
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)


def menu_class_for(filename: str, folder: str, menu_class: list) -> str:
    """The GRUB class Ventoy gives an ISO (its icon is icons/<class>.png):
    first "key" rule contained in the file name (and shorter than it), else
    the "parent" rule of its folder ("/linux/ubuntu" form), else "vtoyiso"."""
    for entry in menu_class or []:
        key = entry.get("key")
        if key and key in filename and len(key) < len(filename) and entry.get("class"):
            return entry["class"]
    norm = "/" + folder.replace("\\", "/").strip("/")
    norm = "/" if norm == "/." else norm
    for entry in menu_class or []:
        if entry.get("parent") == norm and entry.get("class"):
            return entry["class"]
    return "vtoyiso"
