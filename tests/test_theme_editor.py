"""Tests for gui_qt/bridge/theme_editor.py (Personnaliser → Menu de démarrage)
on the demo theme, in a temporary folder: staged changes, slicing, drops,
import/export, save with .bak, theme creation, preview image."""

import gc
import io
import json
import os
import sys
import zipfile
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from core import grub_theme as gt  # noqa: E402
from gui_qt.bridge.theme_editor import ThemeEditor, ThemePreviewProvider  # noqa: E402
from gui_qt.bridge.workers import wait_for_tasks  # noqa: E402
from gui_qt.demo import make_demo_theme  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture(autouse=True)
def drain_tasks(qapp):
    yield
    for _ in range(3):
        wait_for_tasks(qapp)
    gc.collect()
    wait_for_tasks(qapp)


@pytest.fixture
def drive(tmp_path):
    mount = tmp_path / "drive"
    (mount / "ventoy").mkdir(parents=True)
    make_demo_theme(str(mount), ["ubuntu", "manjaro"])
    return mount


def editor_for(mount) -> ThemeEditor:
    ed = ThemeEditor(None)
    ed._mount = str(mount)
    ed.reload()
    return ed


def png_file(path, size=(30, 30), color=(255, 0, 0, 255)):
    from PIL import Image
    Image.new("RGBA", size, color).save(path)
    return str(path)


def test_no_drive():
    ed = ThemeEditor(None)
    assert not ed.hasDrive and not ed.hasTheme and ed.changeCount == 0
    assert ed.render_image().width() > 0


def test_loads_the_drive_theme(drive):
    ed = editor_for(drive)
    assert ed.hasTheme and ed.themeDir == "ventoy/theme/"
    st = {e["id"]: e["status"] for e in ed.elements}
    assert st["menu"] == "complete" and st["background"] == "complete" and st["fonts"] == "optional"
    assert ed.detail["id"] == "menu" and ed.detail["okCount"] == 9
    assert {z["id"] for z in ed.zones} >= {"menu", "title", "countdown", "hotkeys"}
    assert all(0 <= z["x"] <= 1 and 0 <= z["y"] <= 1 for z in ed.zones)


def test_set_value_is_staged_until_saved(drive):
    ed = editor_for(drive)
    path = drive / "ventoy" / "theme" / "theme.txt"
    before = path.read_text()
    ed.select("title")
    ed.setValue("title-text", "Ma clé")
    ed.setValue("title-text", "Ma clé")            # same value: one change
    assert ed.changeCount == 1
    assert path.read_text() == before
    assert any(p["value"] == "Ma clé" for p in ed.detail["props"])
    ed.revert()
    assert ed.changeCount == 0 and all(p["value"] != "Ma clé" for p in ed.detail["props"])


def test_save_writes_with_bak(drive, qapp):
    ed = editor_for(drive)
    ed.select("selection")
    ed.setValue("item_color", "#123456")
    ed.select("background")
    ed.setValue("json:gfxmode", "1366x768")
    msgs = []
    ed.message.connect(lambda k, t: msgs.append((k, t)))
    ed.save()
    wait_for_tasks(qapp)
    theme = drive / "ventoy" / "theme"
    assert 'item_color = "#123456"' in (theme / "theme.txt").read_text()
    assert 'item_color = "#c7d2e0"' in (theme / "theme.txt.bak").read_text()
    data = json.loads((drive / "ventoy" / "ventoy.json").read_text())
    assert data["theme"]["gfxmode"] == "1366x768" and data["menu_class"]
    assert msgs == [("info", "saved")] and ed.changeCount == 0


def test_slice_and_drop_images(drive, tmp_path):
    ed = editor_for(drive)
    ed.select("terminal")
    ed.sliceImage(png_file(tmp_path / "frame.png", (60, 60)), 0)
    assert {"terminal_box_%s.png" % p for p in gt.NINE} <= set(ed._overlay)
    assert ed.changeCount == 1      # 9 pieces, one action

    ed.select("background")
    ed.dropFiles(["file://" + png_file(tmp_path / "My Wallpaper.PNG")])
    assert "background.png" in ed._overlay
    ed.select("icons")
    ed.dropFiles([png_file(tmp_path / "Manjaro.png")])
    assert "icons/manjaro.png" in ed._overlay
    ed.select("menu")
    ed.dropFiles([png_file(tmp_path / "x_nw.png"), png_file(tmp_path / "x_c.png")])
    assert "menu_nw.png" in ed._overlay and "menu_c.png" in ed._overlay
    msgs = []
    ed.message.connect(lambda k, t: msgs.append(t))
    ed.dropFiles([str(tmp_path / "notes.txt")])
    assert msgs == ["png"]


def test_import_and_export(drive, tmp_path):
    ed = editor_for(drive)
    out = tmp_path / "export"
    ed.setValue("left", "10%")
    ed.exportZip("file://" + str(out))
    with zipfile.ZipFile(str(out) + ".zip") as z:
        names = z.namelist()
        assert "theme/theme.txt" in names and "theme/menu_c.png" in names
        assert "left = 10%" in z.read("theme/theme.txt").decode()
    src = tmp_path / "other.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("Cool/theme.txt", 'title-text: "Cool"\n')
        z.writestr("Cool/background.png", b"png")
    ed.importZip(str(src))
    assert ed._doc.get_global("title-text") == "Cool" and ed._overlay["background.png"] == b"png"
    msgs = []
    ed.message.connect(lambda k, t: msgs.append(t))
    ed.importZip(str(tmp_path / "missing.zip"))
    assert msgs == ["zip"]


def test_create_theme_on_a_bare_drive(tmp_path, qapp):
    mount = tmp_path / "bare"
    (mount / "ventoy").mkdir(parents=True)
    ed = editor_for(mount)
    assert ed.hasDrive and not ed.hasTheme

    def fake_create(m):
        theme = os.path.join(m, "ventoy", "theme")
        os.makedirs(theme)
        with open(os.path.join(theme, "theme.txt"), "w") as f:
            f.write('title-text: "x"\n')
        with open(os.path.join(m, "ventoy", "ventoy.json"), "w") as f:
            json.dump({"theme": {"file": "/ventoy/theme/theme.txt"}}, f)
        return os.path.join(m, "ventoy", "ventoy.json"), theme, None

    with patch("gui_qt.bridge.theme_editor.create_default_theme", fake_create):
        ed.createTheme()
        wait_for_tasks(qapp)
    assert ed.hasTheme and ed.busy == ""


@pytest.mark.skipif(not gt.grub_mkfont(), reason="grub-mkfont not installed")
def test_fonts_are_converted(drive, qapp):
    ed = editor_for(drive)
    ed.select("fonts")
    ttf = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "Inter-Regular.ttf")
    ed.dropFiles([ttf])
    wait_for_tasks(qapp)
    for _ in range(3):
        wait_for_tasks(qapp)
    names = [n for n in ed._overlay if n.endswith(".pf2")]
    assert "inter_regular_16.pf2" in names and "inter_regular_32.pf2" in names
    assert "/ventoy/theme/inter_regular_16.pf2" in ed._json["fonts"]
    assert ed.detail["files"] and ed.busy == ""


def test_preview_and_resolution(drive):
    ed = editor_for(drive)
    rev = ed.previewRev
    ed.resolution = "1024x768"
    ed.moveSelection(1)
    assert ed.previewRev == rev + 2
    img = ThemePreviewProvider(ed).requestImage("x", None, None)
    assert (img.width(), img.height()) == (1024, 768)      # only big screens are scaled down
    ed.resolution = "1920x1080"
    img = ThemePreviewProvider(ed).requestImage("x", None, None)
    assert (img.width(), img.height()) == (1280, 720)
    ed.resolution = "bogus"
    assert ed.resolution == "1920x1080"


def test_install_a_default_set_for_missing_pictures(drive):
    """"N manquants" always comes with a way out: a plain set of pictures,
    staged like any change (the countdown had neither drop zone nor slicing)."""
    theme = drive / "ventoy" / "theme"
    for f in theme.glob("progress_highlight_*.png"):
        f.unlink()
    ed = editor_for(drive)
    ed.select("countdown")
    d = ed.detail
    assert d["canDefault"] and d["missing"] == 9
    assert {e["id"]: e["status"] for e in ed.elements}["countdown"] == "missing"
    msgs = []
    ed.message.connect(lambda k, t: msgs.append(t))
    ed.installDefaults()
    assert msgs == ["defaults:9"] and ed.changeCount == 1
    assert not ed.detail["canDefault"] and ed.detail["missing"] == 0
    assert {e["id"]: e["status"] for e in ed.elements}["countdown"] == "complete"
    assert not (theme / "progress_highlight_c.png").exists()      # nothing written before saving
    ed.save()
    for _ in range(3):
        wait_for_tasks()
    assert (theme / "progress_highlight_c.png").exists()
    assert (theme / "progress_bar_c.png").read_bytes()            # existing pieces kept


def test_default_set_for_a_box_without_pictures(drive):
    theme = drive / "ventoy" / "theme"
    for f in theme.glob("terminal_box_*.png"):
        f.unlink()
    ed = editor_for(drive)
    ed.select("terminal")
    assert ed.detail["canDefault"] and ed.detail["okCount"] == 0
    ed.installDefaults()
    assert "terminal-box" in ed._doc.text and ed.detail["okCount"] == 9
    ed.select("fonts")
    assert not ed.detail["canDefault"]


def test_theme_files_found_whatever_their_case(tmp_path):
    from core import grub_theme as gt
    os.makedirs(tmp_path / "Icons")
    (tmp_path / "Icons" / "Clonezilla.png").write_bytes(b"x")
    assert gt.find_file(str(tmp_path), "icons/clonezilla.png").endswith("Clonezilla.png")
    assert gt.find_file(str(tmp_path), "icons/gparted.png") == ""


# --- ready-made themes (core/grub_presets.py) -------------------------------------------

def _selection_box(files: dict, pattern="select_*.png"):
    """(top, bottom, left/right piece height) of a selection box, as GRUB measures it."""
    from PIL import Image
    img = {part: Image.open(io.BytesIO(files[name]))
           for part, name in zip(gt.NINE, gt.pattern_files(pattern, gt.NINE)) if name in files}
    _, _, top, bottom = gt._pads(img)
    return top, bottom, img["w"].height


@pytest.mark.parametrize("pid", [p for p in __import__("core.grub_presets", fromlist=["x"]).PRESET_IDS
                                 if p != "blank"])
def test_preset_selection_stays_on_its_line(pid):
    """GRUB draws the selected line's box item_height + top + bottom pieces
    tall, from the top of the line: with item_spacing 6 and 12 px pieces
    the highlight covered the next line."""
    from core import grub_presets as gp
    text, files = gp.build(pid, 1920, 1080)
    bm = gt.ThemeDoc(text).boot_menu()
    ih, sp = int(bm.get("item_height")), int(bm.get("item_spacing"))
    top, bottom, side = _selection_box(files)
    assert top + bottom <= sp, (pid, top, bottom, sp)
    assert side == ih            # the rounded ends are drawn at the line's height, not stretched


def test_default_selection_fits_the_theme_line(tmp_path):
    doc = gt.ThemeDoc('''+ boot_menu {
  item_height = 36
  item_spacing = 4
  selected_item_pixmap_style = "sel_*.png"
}
''')
    files = gt.default_files(doc, "selection", str(tmp_path))
    top, bottom, side = _selection_box(files, "sel_*.png")
    assert top + bottom <= 4 and side == 36


def test_preview_draws_the_selection_like_grub():
    """The preview adds the top/bottom pieces under the line, as GRUB
    does, so a theme whose selection spills over shows it."""
    from PIL import Image
    doc = gt.ThemeDoc('''+ boot_menu {
  left = 0
  top = 0
  width = 200
  height = 200
  item_height = 20
  item_spacing = 0
  item_padding = 0
  scrollbar = false
  selected_item_pixmap_style = "s_*.png"
}
''')
    def piece(w, h):
        buf = io.BytesIO()
        Image.new("RGBA", (w, h), (255, 0, 0, 255)).save(buf, "PNG")
        return buf.getvalue()
    sizes = {"nw": (4, 10), "n": (4, 10), "ne": (4, 10), "w": (4, 4), "c": (4, 4), "e": (4, 4),
             "sw": (4, 10), "s": (4, 10), "se": (4, 10)}
    overlay = {name: piece(*sizes[part]) for part, name in zip(gt.NINE, gt.pattern_files("s_*.png", gt.NINE))}
    im = gt.render(doc, "", 200, 200, [("a", None), ("b", None), ("c", None)], selected=0, overlay=overlay)
    red = lambda y: im.getpixel((100, y))[:3] == (255, 0, 0)
    assert red(0) and red(39) and not red(41)    # 10 + 20 + 10: over the whole next line


def test_every_preset_is_a_complete_theme():
    from core import grub_presets as gp
    from core import grub_theme as gt
    assert len(gp.PRESETS) >= 5 and gp.PRESET_IDS[-1] == "blank"
    for pid in gp.PRESET_IDS:
        text, files = gp.build(pid, 640, 360)
        doc = gt.ThemeDoc(text)
        assert doc.boot_menu() is not None and doc.timeout_bar() is not None, pid
        exists = lambda path: os.path.basename(path) in {os.path.basename(f) for f in files}
        for eid in gt.ELEMENT_IDS:
            if eid in ("icons", "fonts"):
                continue
            status, missing = gt.element_status(doc, "/nonexistent", eid, exists=exists,
                                                icon_classes=(), fonts=[])
            assert missing == 0, (pid, eid, status)
        assert all(data[:8] == b"\x89PNG\r\n\x1a\n" for data in files.values())
        if pid == "blank":
            assert files == {}
        else:
            assert "background.png" in files and "Unifont" in text
        assert gp.preview(pid, [("a.iso", "icons/x.png")], out_w=160, W=640, H=360).size == (160, 90)
