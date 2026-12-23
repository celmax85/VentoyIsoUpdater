"""core/drive_layout.py: the app version written on the drive, and moving
an older drive's ISOs to the current layout."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import drive_layout as dl  # noqa: E402
from core.ventoy_scanner import VentoyDrive, load_distros_db, scan_isos  # noqa: E402

DB = load_distros_db()


def touch(path, data=b"iso"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def drive(tmp_path):
    mount = str(tmp_path)
    os.makedirs(os.path.join(mount, "ventoy"), exist_ok=True)
    return mount, VentoyDrive(mount_point=mount, label="V",
                              ventoy_json_path=os.path.join(mount, "ventoy", "ventoy.json"))


class TestMarker:
    def test_written_and_read(self, tmp_path):
        mount = str(tmp_path)
        assert dl.read_marker(mount) is None
        assert dl.write_marker(mount, "2.0.1")
        m = dl.read_marker(mount)
        assert m["app_version"] == m["created_with"] == "2.0.1" and m["layout"] == dl.LAYOUT_VERSION
        dl.write_marker(mount, "2.1.0")
        m = dl.read_marker(mount)
        assert m["created_with"] == "2.0.1" and m["app_version"] == "2.1.0"   # creation kept

    def test_needs_update(self):
        assert dl.needs_update(None, "2.1.0")
        assert dl.needs_update({"app_version": "2.0.1", "layout": dl.LAYOUT_VERSION}, "2.1.0")
        assert dl.needs_update({"app_version": "2.1.0", "layout": 0}, "2.1.0")
        assert not dl.needs_update({"app_version": "2.1.0", "layout": dl.LAYOUT_VERSION}, "2.1.0")

    def test_unreadable_marker(self, tmp_path):
        touch(dl.marker_path(str(tmp_path)), b"{oops")
        assert dl.read_marker(str(tmp_path)) is None


class TestLayout:
    def test_plan_and_apply(self, tmp_path):
        mount, d = drive(tmp_path)
        root_iso = touch(os.path.join(mount, "ubuntu-24.04.3-desktop-amd64.iso"))
        old_dir = touch(os.path.join(mount, "isos", "debian-13.2.0-amd64-netinst.iso"))
        ok = touch(os.path.join(mount, "linux", "Fedora Workstation",
                                "Fedora-Workstation-Live-x86_64-44-1.7.iso"))
        unknown = touch(os.path.join(mount, "isos", "mystery.iso"))
        server = touch(os.path.join(
            mount, "26100.32230.260111-0550.lt_release_svc_refresh_SERVER_EVAL_x64FRE_fr-fr.iso"))
        with open(d.ventoy_json_path, "w") as f:
            json.dump({"persistence": [{"image": "/isos/debian-13.2.0-amd64-netinst.iso",
                                        "backend": "/persist.dat"}],
                       "menu_class": [{"parent": "/isos", "class": "debian"}]}, f)

        moves = dl.plan_layout(mount, scan_isos(d, DB), DB)
        by_src = {m.src: m for m in moves}
        assert set(by_src) == {root_iso, old_dir, server}          # canonical / unknown files stay
        assert by_src[root_iso].dst == os.path.join(mount, "linux", "Ubuntu Desktop",
                                                    "ubuntu-24.04.3-desktop-amd64.iso")
        assert by_src[server].dst == os.path.join(
            mount, "server", "Windows Server 2025", "Windows_Server_2025_EVAL_26100.32230_x64_fr-fr.iso")
        assert by_src[server].renamed and not by_src[root_iso].renamed

        done, failed = dl.apply_layout(mount, moves, d.ventoy_json_path)
        assert len(done) == 3 and failed == []
        assert all(os.path.exists(m.dst) and not os.path.exists(m.src) for m in moves)
        assert os.path.exists(ok) and os.path.exists(unknown)       # "isos" kept: not empty
        data = json.load(open(d.ventoy_json_path))
        assert data["persistence"][0]["image"] == "/linux/Debian/debian-13.2.0-amd64-netinst.iso"
        assert dl.plan_layout(mount, scan_isos(d, DB), DB) == []    # nothing left to do

    def test_empty_folders_removed_and_stale_rules_dropped(self, tmp_path):
        mount, d = drive(tmp_path)
        touch(os.path.join(mount, "old", "nested", "debian-13.2.0-amd64-netinst.iso"))
        with open(d.ventoy_json_path, "w") as f:
            json.dump({"menu_class": [{"parent": "/old/nested", "class": "debian"},
                                      {"key": "debian-", "class": "debian"}]}, f)
        dl.apply_layout(mount, dl.plan_layout(mount, scan_isos(d, DB), DB), d.ventoy_json_path)
        assert not os.path.exists(os.path.join(mount, "old"))
        assert json.load(open(d.ventoy_json_path))["menu_class"] == [{"key": "debian-", "class": "debian"}]

    def test_never_overwrites(self, tmp_path):
        mount, d = drive(tmp_path)
        touch(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"), b"new")
        kept = touch(os.path.join(mount, "linux", "Debian", "debian-13.2.0-amd64-netinst.iso"), b"old")
        assert dl.plan_layout(mount, scan_isos(d, DB), DB) == []
        m = dl.Move(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"), kept, "debian", "Debian")
        done, failed = dl.apply_layout(mount, [m])
        assert done == [] and len(failed) == 1 and open(kept, "rb").read() == b"old"

    def test_existing_category_spelling_is_kept(self, tmp_path):
        mount, d = drive(tmp_path)
        os.makedirs(os.path.join(mount, "Linux"))
        touch(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"))
        (m,) = dl.plan_layout(mount, scan_isos(d, DB), DB)
        assert m.dst.startswith(os.path.join(mount, "Linux", "Debian"))


class TestCleanup:
    def test_unused_folders(self, tmp_path):
        mount, d = drive(tmp_path)
        touch(os.path.join(mount, "Memtest86+", "mt86plus_8.10_x86_64.iso.zip"))
        touch(os.path.join(mount, "Memtest86+", "mt86plus_8.10_x86_64.iso_1.zip"))
        touch(os.path.join(mount, "GhostBSD", "GhostBSD-26.1-R15.0p2-GERSHWIN.iso.part"))
        os.makedirs(os.path.join(mount, "Omarchy"))
        os.makedirs(os.path.join(mount, "old", "a", "b"))
        touch(os.path.join(mount, "old", "a", "Thumbs.db"))
        notes = touch(os.path.join(mount, "Docs", "notes.txt"))              # user file: kept
        touch(os.path.join(mount, "Docs", "empty", ".DS_Store"))
        keep_iso = touch(os.path.join(mount, "TEST", "custom-build.iso"))   # unknown image: kept
        touch(os.path.join(mount, "System Volume Information", "IndexerVolumeGuid"))
        paused = touch(os.path.join(mount, "linux", "Debian", "debian-13.2.0-amd64-netinst.iso.part"))

        plan = dl.plan_cleanup(mount, DB, keep=[paused])
        rel = {os.path.relpath(c.folder, mount): sorted(os.path.basename(f) for f in c.files) for c in plan}
        assert rel == {
            "Memtest86+": ["mt86plus_8.10_x86_64.iso.zip", "mt86plus_8.10_x86_64.iso_1.zip"],
            "GhostBSD": ["GhostBSD-26.1-R15.0p2-GERSHWIN.iso.part"],
            "Omarchy": [], "old": ["Thumbs.db"], os.path.join("Docs", "empty"): [".DS_Store"],
        }
        assert dl.apply_cleanup(mount, plan, keep=[paused]) == 5
        assert sorted(os.listdir(mount)) == ["Docs", "System Volume Information", "TEST", "linux", "ventoy"]
        assert os.path.exists(notes) and os.path.exists(keep_iso) and os.path.exists(paused)

    def test_user_files_with_sidecar_extensions_are_kept(self, tmp_path):
        mount, d = drive(tmp_path)
        for name in ("keys/private.asc", "torrents/film.torrent", "docs/contract.pdf.sig",
                     "dl/video.mkv.part"):
            touch(os.path.join(mount, *name.split("/")))
        touch(os.path.join(mount, "old", "debian-13.2.0-amd64-netinst.iso.sha256"))
        assert [os.path.basename(c.folder) for c in dl.plan_cleanup(mount, DB)] == ["old"]

    def test_folders_emptied_by_the_moves(self, tmp_path):
        mount, d = drive(tmp_path)
        iso = touch(os.path.join(mount, "Debian", "debian-13.2.0-amd64-netinst.iso"))
        touch(iso + ".sha256")
        touch(os.path.join(mount, "Debian", "debian-12.0.0-amd64-netinst.iso.zip"))
        moves = dl.plan_layout(mount, scan_isos(d, DB), DB)
        (c,) = dl.plan_cleanup(mount, DB, moves)
        assert os.path.basename(c.folder) == "Debian" and c.emptied
        assert [os.path.basename(f) for f in c.files] == ["debian-12.0.0-amd64-netinst.iso.zip"]
        dl.apply_layout(mount, moves, d.ventoy_json_path)
        dl.apply_cleanup(mount, [c])
        dst = os.path.join(mount, "linux", "Debian", "debian-13.2.0-amd64-netinst.iso")
        assert os.path.exists(dst) and os.path.exists(dst + ".sha256")      # moved with its image
        assert not os.path.exists(os.path.join(mount, "Debian"))

    def test_destination_folders_are_never_removed(self, tmp_path):
        mount, d = drive(tmp_path)
        touch(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"))
        os.makedirs(os.path.join(mount, "linux"))                          # empty for now
        moves = dl.plan_layout(mount, scan_isos(d, DB), DB)
        assert dl.plan_cleanup(mount, DB, moves) == []                     # "linux" receives the ISO
