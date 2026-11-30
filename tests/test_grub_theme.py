"""Tests for core/grub_theme.py: lossless theme.txt editing, elements and
their status, layout, preview rendering, 9-slice, zip import/export, save
with .bak, font conversion."""

import io
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import grub_theme as gt  # noqa: E402

# Shaped like Ventoy's sample theme: odd spacing, inline labels, positions
SAMPLE = """
desktop-image: "background.png"
title-text: " "
title-color: "#ffffff"
message-color: "#f2f2f2"

terminal-box: "terminal_box_*.png"

+ boot_menu {
  left = 10%
  width = 80%
  top = 30%
  height = 50%

  menu_pixmap_style = "menu_*.png"

  item_color = "#ffffff"
  item_height = 30

  selected_item_color= "#f2f2f2"
  selected_item_pixmap_style = "select_*.png"

  scrollbar = true
  scrollbar_width = 10
  scrollbar_thumb = "slider_*.png"
}

+ progress_bar {
  id = "__timeout__"
  text = "@TIMEOUT_NOTIFICATION_SHORT@"
  left = 20%
  width = 60%
  top = 85%
  text_color = "red"
  bar_style = "*"
  highlight_style = "*"
}

+ hbox{
    left = 30%
    top = 95%
    width = 10%
    height = 25
    + label {text = "@VTOY_HOTKEY_TIP@" color = "blue" align = "left"}
}

+ hbox{
    left = 30%+200
    top = 95%-50
    width = 10%
    height = 25
    + label {text = "@VTOY_GRUB2_MODE@" color = "red" align = "left"}
}
"""


def png(w, h, color=(255, 0, 0, 255)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(buf, "PNG")
    return buf.getvalue()


class TestParsing:
    def test_globals_and_components(self):
        d = gt.ThemeDoc(SAMPLE)
        assert d.get_global("desktop-image") == "background.png"
        assert d.get_global("title-text") == " "
        bm = d.boot_menu()
        assert bm.get("left") == "10%" and bm.get("item_height") == "30"
        assert bm.get("selected_item_color") == "#f2f2f2"      # "key= value"
        assert d.timeout_bar().get("text_color") == "red"
        lab = d.find_label(gt.HOTKEY_TIP)
        assert lab.get("color") == "blue" and lab.parent.type == "hbox"
        assert lab.parent.get("top") == "95%"
        assert d.find_label("@VTOY_GRUB2_MODE@").parent.get("left") == "30%+200"

    def test_comments_and_glued_tokens(self):
        d = gt.ThemeDoc('# a comment: not a global\ntitle-text: "A # not a comment"\n'
                        '+ boot_menu {left=5% # trailing\n item_color ="#123456"}\n')
        assert [p.key for p in d.globals] == ["title-text"]
        assert d.get_global("title-text") == "A # not a comment"
        bm = d.boot_menu()
        assert bm.get("left") == "5%" and bm.get("item_color") == "#123456"

    def test_untouched_text_round_trips(self):
        assert gt.ThemeDoc(SAMPLE).text == SAMPLE


class TestEditing:
    def test_edits_only_touch_the_value(self):
        d = gt.ThemeDoc(SAMPLE)
        d.set_prop(d.boot_menu(), "item_color", "#c0ffee")
        d.set_global("title-text", "Ma clé")
        assert d.text == SAMPLE.replace('item_color = "#ffffff"', 'item_color = "#c0ffee"') \
            .replace('title-text: " "', 'title-text: "Ma clé"')

    def test_new_property_goes_on_its_own_line(self):
        d = gt.ThemeDoc(SAMPLE)
        bm = d.boot_menu()
        d.set_prop(bm, "icon_width", "40")
        d.set_prop(bm, "item_font", "Inter Regular 16")    # stale component: re-resolved
        assert "  scrollbar_thumb = \"slider_*.png\"\n  icon_width = 40\n  item_font = \"Inter Regular 16\"\n}" \
            in d.text
        assert gt.ThemeDoc(d.text).boot_menu().get("icon_width") == "40"

    def test_inline_component_and_new_global(self):
        d = gt.ThemeDoc(SAMPLE)
        d.set_prop(d.find_label(gt.HOTKEY_TIP), "font", "Inter Regular 14")
        d.set_global("desktop-color", "#000000")
        d2 = gt.ThemeDoc(d.text)
        assert d2.find_label(gt.HOTKEY_TIP).get("font") == "Inter Regular 14"
        assert d2.get_global("desktop-color") == "#000000"
        assert d2.find_label(gt.HOTKEY_TIP).get("align") == "left"

    def test_quotes_and_bare_values(self):
        d = gt.ThemeDoc(SAMPLE)
        d.set_prop(d.boot_menu(), "item_height", "36")
        assert "item_height = 36\n" in d.text
        d.set_global("title-text", 'Say "hi"')
        assert gt.ThemeDoc(d.text).get_global("title-text") == 'Say "hi"'

    def test_missing_components_are_created(self):
        d = gt.ThemeDoc('title-text: "x"\n')
        gt.set_value(d, "countdown", "text_color", "#ff0000")
        gt.set_value(d, "hotkeys", "color", "#00ff00")
        gt.set_value(d, "menu", "left", "20%")
        d2 = gt.ThemeDoc(d.text)
        assert d2.timeout_bar().get("text_color") == "#ff0000"
        assert d2.find_label(gt.HOTKEY_TIP).get("color") == "#00ff00"
        assert d2.boot_menu().get("left") == "20%"

    def test_remove_global(self):
        d = gt.ThemeDoc(SAMPLE)
        d.remove_global("message-color")
        assert "message-color" not in d.text and d.get_global("title-color") == "#ffffff"


def test_values():
    assert gt.parse_pos("30%", 1000) == 300
    assert gt.parse_pos("95%-25", 1000) == 925
    assert gt.parse_pos("30%+200", 1000) == 500
    assert gt.parse_pos("120", 1000) == 120
    assert gt.parse_pos("bad", 1000, 7) == 7
    assert gt.parse_color("#fff") == (255, 255, 255)
    assert gt.parse_color("#11223344") == (0x11, 0x22, 0x33, 0x44)
    assert gt.parse_color("red") == (255, 0, 0)
    assert gt.parse_color("10, 20, 30") == (10, 20, 30)
    assert gt.color_hex("blue") == "#0000ff"
    assert gt.parse_font("Inter Bold 32") == ("Inter", "Bold", 32)
    assert gt.parse_font("Unifont Regular 16") == ("Unifont", "Regular", 16)
    assert gt.pattern_files("menu_*.png")[0] == "menu_nw.png"
    assert gt.pattern_files("*") == []
    assert gt.pattern_files("slider_*.png", gt.VSLICE) == ["slider_n.png", "slider_c.png", "slider_s.png"]


def test_menu_class_for():
    rules = [{"key": "xubuntu", "class": "xubuntu"}, {"parent": "/linux/ubuntu", "class": "ubuntu"},
             {"parent": "/", "class": "root"}]
    assert gt.menu_class_for("xubuntu-24.04.iso", "linux/ubuntu", rules) == "xubuntu"
    assert gt.menu_class_for("ubuntu-24.04.iso", "linux/ubuntu", rules) == "ubuntu"
    assert gt.menu_class_for("ubuntu-24.04.iso", "linux\\ubuntu\\", rules) == "ubuntu"
    assert gt.menu_class_for("a.iso", ".", rules) == "root"
    assert gt.menu_class_for("a.iso", "other", rules) == "vtoyiso"
    # a key must be strictly shorter than the file name
    assert gt.menu_class_for("xubuntu", "other", rules) == "vtoyiso"


class TestElements:
    def test_status(self, tmp_path):
        d = gt.ThemeDoc(SAMPLE)
        for name in ("background.png", "menu_nw.png", "menu_n.png", "select_c.png"):
            (tmp_path / name).write_bytes(b"x")
        st = {e: gt.element_status(d, str(tmp_path), e, icon_classes=["ubuntu"]) for e in gt.ELEMENT_IDS}
        assert st["background"] == ("complete", 0)
        assert st["menu"] == ("missing", 7)
        assert st["selection"] == ("complete", 0)          # the centre is enough
        assert st["icons"] == ("missing", 1)
        assert st["terminal"] == ("optional", 0)           # no terminal_box_* file at all
        assert st["fonts"] == ("optional", 0)
        assert st["hotkeys"] == ("complete", 0)
        assert gt.element_status(d, str(tmp_path), "fonts", fonts=["/nope.pf2"]) == ("missing", 1)

    def test_files_and_code(self):
        d = gt.ThemeDoc(SAMPLE)
        assert [n for n, _ in gt.element_files(d, "menu")][:2] == ["menu_nw.png", "menu_n.png"]
        assert [n for n, _ in gt.element_files(d, "scrollbar")] == ["slider_n.png", "slider_c.png", "slider_s.png"]
        assert gt.element_files(d, "countdown") == []       # "*" = no images
        assert gt.element_files(d, "icons", ["debian"]) == [("icons/debian.png", "debian")]
        assert gt.element_code(d, "title") == 'title-text: " "\ntitle-color: "#ffffff"'
        assert gt.element_code(d, "hotkeys").startswith("+ hbox{") and gt.HOTKEY_TIP in gt.element_code(d, "hotkeys")
        assert gt.element_code(d, "menu").startswith("+ boot_menu {")

    def test_layout(self):
        lay = gt.layout(gt.ThemeDoc(SAMPLE), 1000, 800)
        assert lay["menu"] == (100, 240, 800, 400)
        assert lay["countdown"][:3] == (200, 680, 600)
        assert lay["hotkeys"][:2] == (300, 760)
        assert "title" not in lay                           # blank title
        assert lay["scrollbar"][2] == 10


class TestRenderAndFiles:
    def test_render_draws_the_theme(self, tmp_path):
        from PIL import Image
        Image.new("RGB", (64, 64), (0, 0, 200)).save(tmp_path / "background.png")
        for name, data in gt.slice_nine(png(30, 30, (0, 255, 0, 255)), "menu", 5).items():
            (tmp_path / name).write_bytes(data)
        img = gt.render(gt.ThemeDoc(SAMPLE), str(tmp_path), 800, 600, [("a.iso", ""), ("b.iso", "icons/x.png")],
                        selected=0)
        assert img.size == (800, 600)
        assert img.getpixel((5, 5)) == (0, 0, 200)          # background, stretched
        assert img.getpixel((82, 182)) == (0, 255, 0)       # menu frame corner
        small = gt.render(gt.ThemeDoc(SAMPLE), str(tmp_path), 1920, 1080, [], out_w=480)
        assert small.size == (480, 270)

    def test_render_survives_missing_and_broken_files(self, tmp_path):
        (tmp_path / "background.png").write_bytes(b"not a png")
        img = gt.render(gt.ThemeDoc(SAMPLE), str(tmp_path), 320, 240, [("a.iso", "icons/a.png")] * 30, selected=29)
        assert img.size == (320, 240)

    def test_overlay_replaces_files(self, tmp_path):
        img = gt.render(gt.ThemeDoc(SAMPLE), str(tmp_path), 100, 100,
                        overlay={"background.png": png(10, 10, (9, 99, 199, 255))})
        assert img.getpixel((50, 2)) == (9, 99, 199)

    def test_slice_nine(self):
        from PIL import Image
        pieces = gt.slice_nine(png(40, 20), "select", 6)
        assert sorted(pieces) == sorted("select_%s.png" % p for p in gt.NINE)
        sizes = {k: Image.open(io.BytesIO(v)).size for k, v in pieces.items()}
        assert sizes["select_nw.png"] == (6, 6) and sizes["select_c.png"] == (28, 8)
        assert Image.open(io.BytesIO(gt.slice_nine(png(4, 4), "m")["m_c.png"])).size == (2, 2)

    def test_save_keeps_bak(self, tmp_path):
        (tmp_path / "theme.txt").write_text("old")
        (tmp_path / "menu_c.png").write_bytes(b"old png")
        gt.save_theme(str(tmp_path), "new", {"menu_c.png": b"new png", "icons/a.png": b"a"})
        assert (tmp_path / "theme.txt").read_text() == "new"
        assert (tmp_path / "theme.txt.bak").read_text() == "old"
        assert (tmp_path / "menu_c.png.bak").read_bytes() == b"old png"
        assert (tmp_path / "icons" / "a.png").read_bytes() == b"a"
        assert not list(tmp_path.glob("*.tmp"))
        with pytest.raises(ValueError):
            gt.save_theme(str(tmp_path), "x", {"../evil.png": b"x"})

    def test_zip_round_trip(self, tmp_path):
        src = tmp_path / "theme"
        (src / "icons").mkdir(parents=True)
        (src / "theme.txt").write_text(SAMPLE)
        (src / "icons" / "a.png").write_bytes(b"a")
        (src / "theme.txt.bak").write_text("old")
        z = tmp_path / "t.zip"
        n = gt.write_theme_zip(str(src), str(z), {"menu_c.png": b"c"}, theme_text="changed")
        assert n == 3
        files = gt.read_theme_zip(str(z))
        assert files == {"theme.txt": b"changed", "icons/a.png": b"a", "menu_c.png": b"c"}

    def test_zip_import_rejects_bad_archives(self, tmp_path):
        bad = tmp_path / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("theme.txt", "x")
            z.writestr("../../evil.sh", "x")
        with pytest.raises(ValueError):
            gt.read_theme_zip(str(bad))
        empty = tmp_path / "empty.zip"
        with zipfile.ZipFile(empty, "w") as z:
            z.writestr("readme.txt", "x")
        with pytest.raises(ValueError):
            gt.read_theme_zip(str(empty))
        nested = tmp_path / "nested.zip"
        with zipfile.ZipFile(nested, "w") as z:
            z.writestr("MyTheme/theme/theme.txt", "x")
            z.writestr("MyTheme/theme/icons/a.png", "a")
            z.writestr("MyTheme/README", "ignored")
        assert gt.read_theme_zip(str(nested)) == {"theme.txt": b"x", "icons/a.png": b"a"}

    def test_pf2_name_and_missing_tool(self, tmp_path):
        assert gt.pf2_name("/x/Inter-Bold.ttf", 24) == "inter_bold_24.pf2"
        assert gt.ttf_to_pf2("a.ttf", 16, str(tmp_path / "a.pf2"), tool=str(tmp_path / "nope")) is False

    @pytest.mark.skipif(not gt.grub_mkfont(), reason="grub-mkfont not installed")
    def test_ttf_to_pf2(self, tmp_path):
        ttf = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "Inter-Regular.ttf")
        out = tmp_path / "inter_16.pf2"
        assert gt.ttf_to_pf2(ttf, 16, str(out))
        assert out.read_bytes()[:4] == b"FILE"
