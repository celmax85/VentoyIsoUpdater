"""Tests for the Python objects behind the Qt interface (gui_qt/bridge):
drive detection/selection, the per-drive session (scan, check, summary,
integrity), profiles and the download queue. Detection, version checks and
hashing are injected: no network, no real drive."""

import gc
import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from core.profiles import Profile, ProfileItem, save_profiles  # noqa: E402
from gui_qt.bridge.distros import DistroCatalog  # noqa: E402
from gui_qt.bridge.downloads import DownloadQueue  # noqa: E402
from gui_qt.bridge.drives import DriveManager, drive_from_folder  # noqa: E402
from gui_qt.bridge.profiles import ProfileManager  # noqa: E402
from gui_qt.bridge.session import CHECK_TTL, DriveSession, parse_size_hint, sort_rows  # noqa: E402
from gui_qt.bridge.workers import wait_for_tasks  # noqa: E402
from gui_qt.demo import Demo  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def prefs(tmp_path):
    d = tmp_path / "cfg"
    with patch("core.preferences._PREFS_DIR", d), patch("core.preferences._PREFS_FILE", d / "prefs.json"):
        import core.preferences as p
        yield p


@pytest.fixture(scope="module")
def demo():
    return Demo()


@pytest.fixture(scope="module")
def catalog(qapp, tmp_path_factory):
    # one catalog for the module: background scans of a finished test may
    # still use it, it must outlive them
    return DistroCatalog(cache_dir=str(tmp_path_factory.mktemp("logos")), fetch_logos=False)


@pytest.fixture(autouse=True)
def drain_tasks(qapp):
    """No background task of a test may run into the next one."""
    yield
    for _ in range(3):
        wait_for_tasks(qapp)
    # Free the test's Qt objects here, on the UI thread: left to the cyclic
    # GC they could be freed from a worker thread, leaving a dangling timer.
    gc.collect()
    wait_for_tasks(qapp)


def sparse_copytree(src, dst):
    """Copies a demo drive keeping its ISOs sparse: same sizes, no disk used
    (a plain copytree writes every byte of the multi-GB fake ISOs)."""
    import shutil

    def copy(a, b):
        if os.path.getsize(a) > 1024 ** 2:
            with open(b, "wb") as f:
                f.truncate(os.path.getsize(a))
        else:
            shutil.copy2(a, b)
    shutil.copytree(src, dst, copy_function=copy)


def settle(qapp, rounds=4):
    for _ in range(rounds):
        wait_for_tasks(qapp)


def make(qapp, demo, catalog, clock=None, detect=None):
    drives = DriveManager(detect=detect or demo.detect, watch=False, default_names=demo.names)
    kw = {"clock": clock} if clock else {}
    session = DriveSession(catalog, drives, checker=demo.check, hasher=demo.hash, **kw)
    drives.rescan()
    settle(qapp)
    return drives, session


# --- helpers -------------------------------------------------------------------

class TestHelpers:
    @pytest.mark.parametrize("hint,expected", [
        ("2.5 GB", int(2.5 * 1024 ** 3)), ("2,5 Go", int(2.5 * 1024 ** 3)),
        ("800 MiB", 800 * 1024 ** 2), ("~4G", 4 * 1024 ** 3),
        ("", 0), (None, 0), ("big", 0),
    ])
    def test_parse_size_hint(self, hint, expected):
        assert parse_size_hint(hint) == expected

    def test_sort_puts_updates_first(self):
        rows = [{"status": s, "name": n, "filename": n} for s, n in
                [("ok", "b"), ("outdated", "z"), ("unknown", "a"), ("outdated", "c"), ("manual", "m")]]
        assert [r["name"] for r in sort_rows(rows)] == ["c", "z", "b", "m", "a"]

    def test_drive_from_folder(self, tmp_path):
        assert drive_from_folder(str(tmp_path / "missing")) is None
        d = drive_from_folder(str(tmp_path))
        assert d.mount_point == str(tmp_path) and d.label == tmp_path.name


# --- drives --------------------------------------------------------------------

class TestDriveManager:
    def test_detection_and_default_selection(self, qapp, prefs, demo, catalog):
        drives, _ = make(qapp, demo, catalog)
        assert drives.ready and drives.hasDrive and drives.count == 3
        assert drives.current["driveId"] == "demo-sandisk"
        assert [r["shortcut"] for r in drives.model.rows()] == [1, 2, 3]

    def test_no_drive(self, qapp, prefs, demo, catalog):
        drives, session = make(qapp, demo, catalog, detect=lambda: [])
        assert drives.ready and not drives.hasDrive and drives.current == {}
        assert session.summary["state"] == "idle"

    def test_failed_detection_still_ready(self, qapp, prefs, demo, catalog):
        def boom():
            raise OSError("lsblk")
        drives, _ = make(qapp, demo, catalog, detect=boom)
        assert drives.ready and not drives.hasDrive

    def test_selection_is_remembered(self, qapp, prefs, demo, catalog):
        drives, _ = make(qapp, demo, catalog)
        drives.select(2)
        assert prefs.get("last_drive_id") == drives.current["driveId"]
        again, _ = make(qapp, demo, catalog)
        assert again.current["driveId"] == drives.current["driveId"]

    def test_unplug_current_falls_back(self, qapp, prefs, demo, catalog):
        present = list(demo.drives)
        drives, _ = make(qapp, demo, catalog, detect=lambda: list(present))
        drives.select(1)
        present.pop(1)
        drives.rescan()
        settle(qapp)
        assert drives.count == 2 and drives.current["driveId"] == "demo-sandisk"

    def test_rename_persists_by_volume_id(self, qapp, prefs, demo, catalog):
        drives, _ = make(qapp, demo, catalog)
        drives.rename("  Clé de Mamie  ")
        assert drives.current["name"] == "Clé de Mamie"
        assert prefs.get("drive_names") == {"demo-sandisk": "Clé de Mamie"}
        drives.rename("")
        assert drives.current["name"] == "" and prefs.get("drive_names") == {}

    def test_automatic_name_parts(self, qapp, prefs, demo, catalog):
        drives, _ = make(qapp, demo, catalog)
        row = drives.current
        assert row["brand"] == "SanDisk" and row["nominalGb"] == 64


# --- session -------------------------------------------------------------------

class TestDriveSession:
    def test_scan_then_check(self, qapp, prefs, demo, catalog):
        _, session = make(qapp, demo, catalog)
        s = session.summary
        assert s["state"] == "done" and s["isoCount"] == 8
        assert (s["outdated"], s["upToDate"], s["manual"]) == (3, 3, 2)
        assert s["pending"] == 0 and s["checkedAt"] > 0
        assert s["isoBytes"] > 0 and s["totalBytes"] > s["freeBytes"] > 0
        assert s["enoughSpace"] and s["updateBytes"] > 0

    def test_most_urgent_row_selected_first(self, qapp, prefs, demo, catalog):
        _, session = make(qapp, demo, catalog)
        statuses = [r["status"] for r in session.model.rows()]
        assert statuses[:3] == ["outdated"] * 3
        assert session.selectedIndex == 0 and session.selected["status"] == "outdated"

    def test_user_selection_survives_recheck(self, qapp, prefs, demo, catalog):
        _, session = make(qapp, demo, catalog)
        session.select(4)
        path = session.selected["path"]
        session.check()
        settle(qapp)
        assert session.selected["path"] == path

    def test_older_drive_offered_the_current_layout(self, qapp, prefs, demo, catalog, tmp_path):
        from core import drive_layout
        from core.version import APP_VERSION
        src = demo.drives[0]
        mount = str(tmp_path / "old")
        sparse_copytree(src.drive.mount_point, mount)
        stray = os.path.join(mount, "debian-13.2.0-amd64-netinst.iso")
        with open(stray, "wb") as f:
            f.write(b"iso")
        drive_layout.write_marker(mount, "1.9.0")
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount,
                                               ventoy_json_path=os.path.join(mount, "ventoy", "ventoy.json")))
        _, session = make(qapp, demo, catalog, detect=lambda: [det])
        offer = session.layoutOffer
        assert offer["keyVersion"] == "1.9.0" and offer["appVersion"] == APP_VERSION
        assert {"name": "Debian", "from": "debian-13.2.0-amd64-netinst.iso",
                "to": "linux/Debian/debian-13.2.0-amd64-netinst.iso"} in offer["moves"]

        session.reorganizeDrive()
        settle(qapp, 8)
        assert session.layoutOffer == {}
        assert not os.path.exists(stray)
        assert os.path.exists(os.path.join(mount, "linux", "Debian", "debian-13.2.0-amd64-netinst.iso"))
        marker = drive_layout.read_marker(mount)
        assert marker["app_version"] == APP_VERSION and marker["created_with"] == "1.9.0"
        assert any(r["filename"] == "debian-13.2.0-amd64-netinst.iso" for r in session.model.rows())

    def test_switching_drive_while_reorganizing(self, qapp, prefs, demo, catalog, tmp_path):
        src = demo.drives[0]
        mount = str(tmp_path / "old")
        sparse_copytree(src.drive.mount_point, mount)
        with open(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"), "wb") as f:
            f.write(b"iso")
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        _, session = make(qapp, demo, catalog, detect=lambda: [det])
        first = session._drive_id
        assert first in session._cache
        session.reorganizeDrive()
        session._drive_id, offer = "another", {"count": 1}      # another drive chosen meanwhile
        session._set_layout(offer, ([], []))
        settle(qapp, 8)
        assert first not in session._cache                      # its old paths are forgotten
        assert session.layoutOffer == {"count": 1, "busy": False}

    def test_missing_grub_icons_are_completed(self, qapp, prefs, demo, catalog, tmp_path):
        from PIL import Image
        src = demo.drives[0]
        mount = str(tmp_path / "icons")
        sparse_copytree(src.drive.mount_point, mount)
        icons = os.path.join(mount, "ventoy", "theme", "icons")
        os.makedirs(icons, exist_ok=True)
        for f in os.listdir(icons):
            os.remove(os.path.join(icons, f))
        Image.new("RGBA", (8, 8)).save(os.path.join(icons, "Debian.png"))     # other case: kept
        with open(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"), "wb") as f:
            f.write(b"iso")
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount, theme_icons_dir=icons))
        _, session = make(qapp, demo, catalog, detect=lambda: [det])
        names = set(os.listdir(icons))
        assert "Debian.png" in names and "debian.png" not in names
        assert "fedora.png" in names and "ubuntu.png" in names                # bundled logos
        assert all(Image.open(os.path.join(icons, n)).size[0] <= 128 for n in names)

    def test_cryptic_name_offered_on_an_organized_drive(self, qapp, prefs, demo, catalog, tmp_path):
        from core import drive_layout, hash_cache
        from core.version import APP_VERSION
        src = demo.drives[0]
        mount = str(tmp_path / "key")
        folder = os.path.join(mount, "Mes Windows")                       # the user's own folder: kept
        os.makedirs(folder)
        old = os.path.join(folder, "Windows11_Client_x64_fr-fr_26300_9457.iso")
        for p in (old, os.path.join(mount, "debian-13.2.0-amd64-netinst.iso")):
            with open(p, "wb") as f:
                f.write(b"iso")
        hash_cache.store(old, "sha256", "ab" * 32)
        drive_layout.write_marker(mount, APP_VERSION)
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount, ventoy_json_path=None))
        _, session = make(qapp, demo, catalog, detect=lambda: [det])
        offer = session.layoutOffer
        assert offer["namesOnly"] and offer["folders"] == 0
        assert [(m["from"], m["to"]) for m in offer["moves"]] == [
            ("Mes Windows/" + os.path.basename(old), "Mes Windows/Win11_26H2_French_x64.iso")]
        session.dismissLayout()
        session.rescan()
        settle(qapp)
        assert session.layoutOffer == {}                                  # declined for this file
        prefs.set_key("rename_dismissed", {})
        session.rescan()
        settle(qapp)
        session.reorganizeDrive()
        settle(qapp, 8)
        new = os.path.join(folder, "Win11_26H2_French_x64.iso")
        assert os.path.exists(new) and not os.path.exists(old) and session.layoutOffer == {}
        assert hash_cache.lookup(new, "sha256") == "ab" * 32              # not hashed again

    def test_layout_offer_can_be_postponed(self, qapp, prefs, demo, catalog, tmp_path):
        src = demo.drives[0]
        mount = str(tmp_path / "old")
        sparse_copytree(src.drive.mount_point, mount)
        with open(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"), "wb") as f:
            f.write(b"iso")
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        drives, session = make(qapp, demo, catalog, detect=lambda: [det])
        assert session.layoutOffer["count"] >= 1 and session.layoutOffer["keyVersion"] == ""
        session.dismissLayout()
        assert session.layoutOffer == {}
        session.rescan()
        settle(qapp)
        assert session.layoutOffer == {}          # not again until the next version
        assert os.path.exists(os.path.join(mount, "debian-13.2.0-amd64-netinst.iso"))

    def test_integrity_checked_without_asking_and_remembered(self, qapp, prefs, demo, catalog):
        hashed = []

        def hasher(path, algo="sha256", progress=None, cancelled=None):
            hashed.append(path)
            return demo.hash(path, algo, progress, cancelled)

        drives = DriveManager(detect=demo.detect, watch=False, default_names=demo.names)
        session = DriveSession(catalog, drives, checker=demo.check, hasher=hasher)
        drives.rescan()
        settle(qapp, 8)
        verifiable = [r for r in session.model.rows() if DriveSession._can_verify(r)]
        assert verifiable and all(r["integrity"] == "ok" for r in verifiable)
        assert len(hashed) == len(verifiable)
        assert session.summary["intact"] == len(verifiable) and session.summary["verifying"] == 0

        # plugged in again: the digests are remembered, nothing is read again
        drives2 = DriveManager(detect=demo.detect, watch=False, default_names=demo.names)
        again = DriveSession(catalog, drives2, checker=demo.check, hasher=hasher)
        drives2.rescan()
        settle(qapp, 8)
        assert len(hashed) == len(verifiable)
        assert all(r["integrity"] == "ok" for r in again.model.rows() if DriveSession._can_verify(r))

    def test_damaged_iso_reported(self, qapp, prefs, demo, catalog):
        drives = DriveManager(detect=demo.detect, watch=False, default_names=demo.names)
        session = DriveSession(catalog, drives, checker=demo.check,
                               hasher=lambda p, a="sha256", **_k: "f" * 64)
        drives.rescan()
        settle(qapp, 8)
        assert session.summary["corrupt"] >= 1
        assert any(r["integrity"] == "bad" for r in session.model.rows())

    def test_drive_badge_updated(self, qapp, prefs, demo, catalog):
        drives, _ = make(qapp, demo, catalog)
        assert drives.current["updates"] == 3

    def test_results_cached_per_drive(self, qapp, prefs, demo, catalog):
        now = [1_000_000.0]
        calls = []

        def checker(isos, on_result):
            calls.append(len(isos))
            return demo.check(isos, on_result)

        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=checker, clock=lambda: now[0])
        drives.rescan()
        settle(qapp)
        drives.select(1)
        settle(qapp)
        drives.select(0)
        settle(qapp)
        assert len(calls) == 2 and session.summary["state"] == "done"
        now[0] += CHECK_TTL + 1
        drives.select(1)
        settle(qapp)
        assert len(calls) == 3

    def test_checker_failure_marks_errors(self, qapp, prefs, demo, catalog):
        def offline(isos, on_result):
            raise ConnectionError("offline")
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=offline)
        drives.rescan()
        settle(qapp)
        s = session.summary
        assert s["state"] == "done" and s["outdated"] == 0
        assert s["errors"] + s["unknown"] == s["isoCount"]

    def test_integrity(self, qapp, prefs, demo, catalog):
        _, session = make(qapp, demo, catalog)
        rows = session.model.rows()
        ok = next(i for i, r in enumerate(rows) if r["status"] == "ok" and r["checksum"])
        session.verifyIntegrity(ok)
        settle(qapp)
        assert session.model.row(ok)["integrity"] == "ok"

    def test_integrity_mismatch_and_refusal(self, qapp, prefs, demo, catalog):
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check,
                               hasher=lambda *a, **k: "deadbeef")
        drives.rescan()
        settle(qapp)
        rows = session.model.rows()
        ok = next(i for i, r in enumerate(rows) if r["status"] == "ok" and r["checksum"])
        session.verifyIntegrity(ok)
        settle(qapp)
        assert session.model.row(ok)["integrity"] == "bad"
        outdated = next(i for i, r in enumerate(rows) if r["status"] == "outdated")
        session.verifyIntegrity(outdated)       # no checksum for an old version
        assert session.model.row(outdated)["integrity"] != "checking"

    def test_copy_compared_with_what_was_received(self, qapp, prefs, demo, catalog):
        from core import hash_cache
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check, hasher=lambda *a, **k: "ab" * 32)
        drives.rescan()
        settle(qapp)
        path = session.model.row(0)["path"]
        bare = dict(status="ok", checksum="", checksumAlts=[], checksumType="", integrity="unknown",
                    integrityBasis="", copyChecksum="")
        session.model.update_row(0, **bare)
        assert not session._can_verify(session.model.row(0))         # nothing to compare with
        for received, state in (("ab" * 32, "ok"), ("cd" * 32, "bad")):
            i = session._index_of_path(path)
            session.model.update_row(i, **dict(bare, copyChecksum=received))
            session.verifyIntegrity(i)
            settle(qapp)
            row = session.model.row(session._index_of_path(path))
            assert (row["integrity"], row["integrityBasis"]) == (state, "copy")
        # a faithful copy doesn't prove the release
        i = session._index_of_path(path)
        session.model.update_row(i, **dict(bare, status="manual", copyChecksum="ab" * 32))
        session.verifyIntegrity(i)
        settle(qapp)
        assert session.model.row(session._index_of_path(path))["status"] == "manual"
        # the download's digest is kept for the file, and found again by a scan
        session._on_download_finished({"path": path, "destPath": path, "driveId": "other",
                                       "receivedSha256": "ab" * 32})
        assert hash_cache.lookup(path, hash_cache.RECEIVED) == "ab" * 32
        session.rescan()
        settle(qapp)
        assert session.model.row(session._index_of_path(path))["copyChecksum"] == "ab" * 32

    def test_integrity_against_any_published_hash(self, qapp, prefs, demo, catalog):
        # Windows 10/11: Microsoft publishes one hash per language of the
        # current release; the file's version may even be unknown ("manual")
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check,
                               hasher=lambda *a, **k: "DEADBEEF")
        drives.rescan()
        settle(qapp)
        i = 0
        session.model.update_row(i, status="manual", checksum="", checksumType="sha256",
                                 checksumAlts=["aa" * 32, "deadbeef"])
        session.model.update_row(i, localVersion="", latestVersion="26H2")
        path = session.model.row(i)["path"]
        assert session._can_verify(session.model.row(i))
        session.verifyIntegrity(i)
        settle(qapp)
        i = session._index_of_path(path)
        row = session.model.row(i)
        assert row["integrity"] == "ok"
        assert (row["status"], row["localVersion"]) == ("ok", "26H2")     # the hash proves the release
        # versions checked again: the hash already known proves it at once
        session.model.update_row(i, status="manual", localVersion="")
        session._schedule_integrity()
        assert session.model.row(session._index_of_path(path))["status"] == "ok"
        i = session._index_of_path(path)
        session.model.update_row(i, status="manual", integrity="unknown", checksumAlts=["aa" * 32])
        session.verifyIntegrity(i)
        settle(qapp)
        assert session.model.row(i)["integrity"] == "bad"
        session.model.update_row(i, status="outdated", integrity="unknown")
        assert not session._can_verify(session.model.row(i))   # an older release: not comparable

    def test_drive_isos_for_profiles(self, qapp, prefs, demo, catalog):
        _, session = make(qapp, demo, catalog)
        isos = session.drive_isos()
        assert len(isos) == 8 and sum(i.outdated for i in isos) == 3


# --- profiles ------------------------------------------------------------------

class TestProfileManager:
    def test_states_follow_the_drive(self, qapp, prefs, demo, catalog, tmp_path):
        path = str(tmp_path / "profiles.json")
        save_profiles([Profile("Tout bon", [ProfileItem("debian")]),
                       Profile("Absent", [ProfileItem("gparted")])], path)
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check)
        mgr = ProfileManager(session, path)
        assert [r["state"] for r in mgr.model.rows()] == ["unknown", "unknown"]
        drives.rescan()
        settle(qapp)
        assert [r["state"] for r in mgr.model.rows()] == ["ok", "absent"]
        assert mgr.count == 2

    def test_file_changes_are_picked_up(self, qapp, prefs, tmp_path):
        path = str(tmp_path / "profiles.json")
        mgr = ProfileManager(None, path)
        assert mgr.count == 0
        save_profiles([Profile("Nouveau", [ProfileItem("debian")])], path)
        mgr.reload()
        assert [r["name"] for r in mgr.model.rows()] == ["Nouveau"]


# --- downloads -----------------------------------------------------------------

class TestDownloadQueue:
    def test_queue_and_current(self, qapp, prefs):
        q = DownloadQueue()
        assert not q.active and q.current == {}
        a = q.add("Fedora 45", "fedora_workstation", total_bytes=100)
        q.add("Ubuntu 26.04", "ubuntu_desktop", total_bytes=200)
        assert q.active and q.current["downloadId"] == a and q.queuedCount == 1
        q.update(a, state="running", doneBytes=40)
        q.togglePause()
        assert q.current["state"] == "paused"
        q.remove(a)
        assert q.current["name"] == "Ubuntu 26.04" and q.queuedCount == 0

    def test_invalid_state(self, qapp, prefs):
        q = DownloadQueue()
        with pytest.raises(ValueError):
            q.update(q.add("x"), state="exploded")

    def test_rate_limit_persisted(self, qapp, prefs):
        q = DownloadQueue()
        q.rateLimit = 20 * 1024 ** 2
        assert prefs.get("download_rate_limit") == 20 * 1024 ** 2
        assert DownloadQueue().rateLimit == 20 * 1024 ** 2
        q.rateLimit = -5
        assert q.rateLimit == 0


# --- download engine (step 3) -------------------------------------------------

from dataclasses import replace as dc_replace  # noqa: E402

from core.downloader import DownloadCancelled, DownloadInterrupted, NotEnoughSpace, partial_path  # noqa: E402


class FakeFetch:
    """Writes the file at once; can fail a number of times first."""

    def __init__(self, fail_with=None, fail_times=0, block=None):
        self.fail_with, self.fail_times, self.block = fail_with, fail_times, block
        self.calls = []

    def __call__(self, url, dest, on_progress=None, cancel_event=None, rate_limiter=None, **kw):
        self.calls.append((url, dest, kw.get("checksum")))
        if self.block is not None:          # wait until released or cancelled
            while not self.block.is_set():
                if cancel_event.is_set():
                    raise DownloadCancelled("x")
                self.block.wait(0.01)
        if self.fail_times:
            self.fail_times -= 1
            raise self.fail_with
        with open(dest, "wb") as f:
            f.write(b"iso")
        if on_progress:
            on_progress(100, 100)
        return dest


def run_queue(qapp, rounds=6):
    for _ in range(rounds):
        wait_for_tasks(qapp)


class TestDownloadEngine:
    def test_runs_one_after_another(self, qapp, prefs, tmp_path):
        fetch = FakeFetch()
        q = DownloadQueue(fetch=fetch)
        done = []
        q.finished.connect(lambda info: done.append(info["name"]))
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"), total=100)
        q.enqueue("B", "http://x/b", str(tmp_path / "b.iso"), total=100)
        q.enqueue("A again", "http://x/a", str(tmp_path / "a.iso"))   # same file: ignored
        run_queue(qapp)
        assert done == ["A", "B"] and len(fetch.calls) == 2
        assert not q.active and q.finishedCount == 2
        q.clearFinished()
        assert q.count == 0

    def test_network_cut_is_retried(self, qapp, prefs, tmp_path):
        now = [1000.0]
        fetch = FakeFetch(DownloadInterrupted("cut"), fail_times=1)
        q = DownloadQueue(fetch=fetch, clock=lambda: now[0])
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"))
        run_queue(qapp)
        row = q.model.row(0)
        assert row["state"] == "waiting" and row["errorKind"] == "network"
        assert row["retryAt"] == pytest.approx((1000 + 5) * 1000)
        now[0] += 6
        q._pump()
        run_queue(qapp)
        assert q.model.row(0)["state"] == "done"

    def test_no_retry_when_auto_resume_is_off(self, qapp, prefs, tmp_path):
        prefs.set_key("auto_resume", False)
        q = DownloadQueue(fetch=FakeFetch(DownloadInterrupted("cut"), fail_times=1))
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"))
        run_queue(qapp)
        row = q.model.row(0)
        assert row["state"] == "failed" and row["errorKind"] == "network"

    @pytest.mark.parametrize("exc,kind", [
        (NotEnoughSpace(10, 1), "space"), (OSError("removed"), "disk"),
    ])
    def test_errors_fail_with_a_kind(self, qapp, prefs, tmp_path, exc, kind):
        q = DownloadQueue(fetch=FakeFetch(exc, fail_times=1))
        failed = []
        q.failed.connect(lambda info: failed.append(info["errorKind"]))
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"))
        run_queue(qapp)
        assert failed == [kind] and q.model.row(0)["state"] == "failed"
        q.retry(q.model.row(0)["downloadId"])
        run_queue(qapp)
        assert q.model.row(0)["state"] == "done"

    def test_pause_whole_queue_and_resume(self, qapp, prefs, tmp_path):
        import threading
        gate = threading.Event()
        q = DownloadQueue(fetch=FakeFetch(block=gate))
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"))
        q.enqueue("B", "http://x/b", str(tmp_path / "b.iso"))
        assert q.current["name"] == "A" and q.current["state"] == "running"
        q.togglePause()
        run_queue(qapp)
        assert q.allPaused and q.current["name"] == "A"
        assert [r["state"] for r in q.model.rows()] == ["paused", "queued"]   # B did not start
        gate.set()
        q.togglePause()
        run_queue(qapp)
        assert [r["state"] for r in q.model.rows()] == ["done", "done"]

    def test_cancel_removes_partial_file(self, qapp, prefs, tmp_path):
        import threading
        gate = threading.Event()
        dest = str(tmp_path / "a.iso")
        open(partial_path(dest), "wb").write(b"half")
        q = DownloadQueue(fetch=FakeFetch(block=gate))
        q.cancel(q.enqueue("A", "http://x/a", dest))
        run_queue(qapp)
        assert q.count == 0 and not os.path.exists(partial_path(dest))

    def test_after_step_runs_and_never_breaks(self, qapp, prefs, tmp_path):
        seen = []

        def after(path):
            seen.append(path)
            raise RuntimeError("ventoy.json read-only")
        q = DownloadQueue(fetch=FakeFetch())
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"), after=after)
        run_queue(qapp)
        assert seen == [str(tmp_path / "a.iso")] and q.model.row(0)["state"] == "done"


class TestUpdates:
    @pytest.fixture
    def fast_demo(self, demo):
        old = Demo.FETCH_STEP
        Demo.FETCH_STEP = 64 * 1024 ** 3
        yield demo
        Demo.FETCH_STEP = old

    def build(self, qapp, demo, catalog, detect=None):
        q = DownloadQueue(fetch=demo.fetch)
        drives = DriveManager(detect=detect or demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check, downloads=q)
        drives.rescan()
        settle(qapp)
        return q, drives, session

    def test_update_all_then_cleanup(self, qapp, prefs, fast_demo, catalog, tmp_path):
        # a private copy of the demo drive: this test writes files on it
        import shutil
        src = fast_demo.drives[1]                       # "atelier": 1 update
        mount = str(tmp_path / "atelier")
        sparse_copytree(src.drive.mount_point, mount)
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        q, drives, session = self.build(qapp, fast_demo, catalog, detect=lambda: [det])
        assert session.summary["outdated"] == 1 and session.summary["updatable"] == 1
        old = next(r for r in session.model.rows() if r["status"] == "outdated")
        session.updateAll()
        assert q.count == 1 and q.model.row(0)["replaces"] == old["path"]
        settle(qapp, 8)
        s = session.summary
        assert s["outdated"] == 0 and s["superseded"] == 1 and s["isoCount"] == 3
        offer = session.cleanupOffer
        assert offer["replaces"] == old["path"] and offer["oldVersion"] == old["localVersion"]
        session.deleteOld()
        settle(qapp)
        assert not os.path.exists(old["path"]) and session.cleanupOffer == {}
        assert session.summary["superseded"] == 0 and session.summary["isoCount"] == 2

    def test_not_enough_space_asks_first(self, qapp, prefs, fast_demo, catalog):
        small = [dc_replace(d, free=1024 ** 3) for d in fast_demo.drives]
        q, drives, session = self.build(qapp, fast_demo, catalog, detect=lambda: small)
        session.updateAll()
        req = session.spaceRequest
        assert q.count == 0 and req["count"] == 3 and req["missingBytes"] > 0
        assert req["candidates"] and all(c["sizeBytes"] > 0 for c in req["candidates"])
        session.cancelSpaceRequest()
        assert session.spaceRequest == {} and q.count == 0

    def test_delete_iso(self, qapp, prefs, fast_demo, catalog, tmp_path):
        import shutil
        src = fast_demo.drives[2]
        mount = str(tmp_path / "bts")
        sparse_copytree(src.drive.mount_point, mount)
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        _, _, session = self.build(qapp, fast_demo, catalog, detect=lambda: [det])
        n = session.summary["isoCount"]
        path = session.model.row(0)["path"]
        session.deleteIso(0)
        assert not os.path.exists(path) and session.summary["isoCount"] == n - 1


# --- "Ajouter des ISO" (step 4) -----------------------------------------------

from sources.base import VersionInfo  # noqa: E402
from gui_qt.bridge.addisos import AddIsos, matches  # noqa: E402


class TestAddIsos:
    def build(self, qapp, demo, catalog, tmp_path, latest=None, detect=None):
        import shutil
        src = demo.drives[0]
        mount = str(tmp_path / "sandisk")
        sparse_copytree(src.drive.mount_point, mount)
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        q = DownloadQueue(fetch=FakeFetch())
        drives = DriveManager(detect=detect or (lambda: [det]), watch=False)
        session = DriveSession(catalog, drives, checker=demo.check, downloads=q)
        profiles = ProfileManager(session, str(tmp_path / "profiles.json"))
        add = AddIsos(catalog, session, q, profiles, latest=latest or demo.latest,
                      all_versions=demo.all_versions)
        drives.rescan()
        settle(qapp)
        return add, q, session, profiles, mount

    def test_suggestions_know_what_is_on_the_drive(self, qapp, prefs, demo, catalog, tmp_path):
        add, *_ = self.build(qapp, demo, catalog, tmp_path)
        assert add.need == "repair"
        rows = {r["distroId"]: r for r in add.suggestions.rows()}
        assert list(rows) == ["hirens", "systemrescue", "clonezilla", "gparted", "memtest86plus"]
        assert rows["hirens"]["onDrive"] and not rows["systemrescue"]["onDrive"]
        assert rows["memtest86plus"]["level"] == "beginner" and rows["gparted"]["sizeBytes"] > 0
        add.need = "linux"
        assert add.suggestions.row(0)["distroId"] == "linuxmint_cinnamon"
        add.need = "nope"
        assert add.need == "linux"

    def test_add_queues_into_the_category_folder(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, _s, _p, mount = self.build(qapp, demo, catalog, tmp_path)
        add.add("systemrescue")
        assert add.suggestions.row(1)["addState"] == "fetching"
        settle(qapp)
        job = q.model.row(0)
        assert job["name"] == "SystemRescue 12.01" and job["distroId"] == "systemrescue"
        assert job["destPath"].startswith(os.path.join(mount, "")) and job["replaces"] == ""
        assert job["destPath"].endswith("systemrescue-12.01-amd64.iso")
        settle(qapp, 8)
        # downloaded, scanned again: now on the drive
        assert next(r for r in add.suggestions.rows() if r["distroId"] == "systemrescue")["onDrive"]

    def test_cards_show_the_version_once_the_page_is_shown(self, qapp, prefs, demo, catalog, tmp_path):
        calls = []

        def latest(cfg):
            calls.append(cfg["id"])
            return demo.latest(cfg)

        add, q, *_ = self.build(qapp, demo, catalog, tmp_path, latest=latest)
        assert calls == [] and add.suggestions.row(1)["version"] == ""      # page not shown: nothing asked
        add.active = True
        assert add.suggestions.row(1)["versionState"] == "loading"
        settle(qapp)
        rows = {r["distroId"]: r for r in add.suggestions.rows()}
        assert rows["systemrescue"]["version"] == "12.01" and rows["gparted"]["version"] == "1.7.0-8"
        assert rows["hirens"]["versionState"] == "none"                       # the source gave nothing
        asked = len(calls)
        add.add("systemrescue")                                               # the shown version is reused
        assert len(calls) == asked and q.model.row(0)["name"] == "SystemRescue 12.01"
        add.need = "repair"
        add.refresh()
        settle(qapp)
        assert len(calls) == asked                                            # asked once per session

    def test_edit_a_selection(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, session, profiles, _m = self.build(qapp, demo, catalog, tmp_path)

        def rows():
            return {r["distroId"]: r for r in add.selectionItems.rows()}

        add.openSelection("discover_linux")
        settle(qapp)
        r = rows()
        assert list(r) == ["linuxmint_cinnamon", "ubuntu_desktop", "zorin_core", "fedora_workstation"]
        assert not r["ubuntu_desktop"]["include"] and r["ubuntu_desktop"]["localVersion"] == "24.04.3"
        assert r["linuxmint_cinnamon"]["include"] and r["linuxmint_cinnamon"]["latestVersion"] == "22.2"
        assert r["ubuntu_desktop"]["supportsLts"] and r["ubuntu_desktop"]["ltsVersion"] == "26.04.1"
        assert not r["fedora_workstation"]["supportsLts"]
        # Ubuntu: latest LTS; Zorin: a precise older version; Fedora: not taken
        add.setSelectionRule("ubuntu_desktop", "lts")
        add.pickVersionFor("zorin_core")
        settle(qapp)
        i = next(i for i, v in enumerate(add.versions.rows()) if v["version"] == "17.3")
        add.pickVersion(i)
        r = rows()
        assert r["ubuntu_desktop"]["include"] and r["ubuntu_desktop"]["rule"] == "lts"
        assert (r["zorin_core"]["rule"], r["zorin_core"]["version"]) == ("pinned", "17.3")
        assert add.editedSelection["count"] == 3 and add.editedSelection["addable"] == 3
        add.addSelectionItems()
        settle(qapp)
        names = sorted(j["name"] for j in q.model.rows())
        assert names == ["Linux Mint Cinnamon 22.2", "Ubuntu Desktop 26.04.1", "Zorin OS Core 17.3"]
        # the same choices as a profile: the three rules of the profiles
        pid = add.profileFromEditedSelection()
        prof = next(p for p in profiles._profiles if p.id == pid)
        assert [(i.distro_id, i.rule, i.version) for i in prof.items] == [
            ("linuxmint_cinnamon", "latest", None), ("ubuntu_desktop", "lts", None), ("zorin_core", "pinned", "17.3")]
        add.closeSelection()
        assert add.selectionItems.rowCount() == 0 and add.editedSelection == {}

    def test_one_card_per_system_desktop_chosen_after_add(self, qapp, prefs, demo, catalog, tmp_path):
        def latest(cfg):
            return VersionInfo(version="1.0", download_url="https://example.invalid/%s.iso" % cfg["id"],
                               filename="%s-1.0.iso" % cfg["id"])

        add, q, *_ = self.build(qapp, demo, catalog, tmp_path, latest=latest)
        add.category = "linux"
        rows = {r["distroId"]: r for r in add.catalogModel.rows()}
        assert "kubuntu" not in rows and "linuxmint_xfce" not in rows and "manjaro_gnome" not in rows
        ubuntu = rows["ubuntu_desktop"]
        assert ubuntu["name"] == "Ubuntu"
        eds = {e["distroId"]: e for e in ubuntu["editions"]}
        assert {"kubuntu", "xubuntu", "lubuntu"} <= set(eds) and eds["ubuntu_desktop"]["isDefault"]
        assert eds["kubuntu"]["labelEn"].startswith("KDE Plasma")
        assert rows["debian"]["editions"] == []                     # a single edition: no choice
        assert rows["ubuntu_server"]["name"] == "Ubuntu Server"     # another product, its own card
        # the needs keep the edition they name
        add.need = "linux"
        mint = add.suggestions.row(0)
        assert mint["distroId"] == "linuxmint_cinnamon" and mint["name"] == "Linux Mint"
        assert [e["distroId"] for e in mint["editions"]] == ["linuxmint_cinnamon", "linuxmint_mate",
                                                             "linuxmint_xfce"]
        # the desktop picked in the menu is what gets queued
        add.add("linuxmint_xfce")
        settle(qapp)
        assert q.model.row(0)["distroId"] == "linuxmint_xfce"
        states = {e["distroId"]: e["addState"] for e in add.suggestions.row(0)["editions"]}
        assert states["linuxmint_xfce"] in ("queued", "done") and states["linuxmint_mate"] == ""
        # a search on a desktop finds its system
        add.query = "kubuntu"
        assert add.results.row(0)["distroId"] == "ubuntu_desktop"
        assert add.distroCount < len(catalog.db["distros"])

    def test_each_finished_download_shows_on_the_drive_at_once(self, qapp, prefs, demo, catalog, tmp_path):
        import threading
        release = threading.Event()

        def fetch(url, dest, on_progress=None, cancel_event=None, **_kw):
            if "gparted" in dest:           # the second one waits
                while not release.is_set():
                    if cancel_event.is_set():
                        raise DownloadCancelled("x")
                    release.wait(0.01)
            with open(dest, "wb") as f:
                f.write(b"iso")
            return dest

        def names():
            return [r["filename"] for r in session.model.rows()]

        def wait_until(cond, timeout=10.0):
            # the second download is blocked: settle() would wait for it
            import time
            from PySide6.QtCore import QThreadPool
            end = time.monotonic() + timeout
            while not cond() and time.monotonic() < end:
                QThreadPool.globalInstance().waitForDone(20)
                qapp.processEvents()
            return cond()

        add, q, session, *_ = self.build(qapp, demo, catalog, tmp_path)
        q._fetch = fetch
        add.add("systemrescue")
        add.add("gparted")
        assert wait_until(lambda: "systemrescue-12.01-amd64.iso" in names()
                          and session.model.row(0)["status"] != "checking")
        names = names()
        assert "systemrescue-12.01-amd64.iso" in names           # the queue isn't done yet
        assert q.has_active() and session.summary["isoCount"] == len(names)
        release.set()
        settle(qapp, 8)
        assert any("gparted" in r["filename"] for r in session.model.rows())

    def test_manual_distro_opens_the_website(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, *_ = self.build(qapp, demo, catalog, tmp_path)
        with patch("gui_qt.bridge.addisos.QDesktopServices.openUrl") as open_url:
            add.add("windows11")
        assert open_url.called and q.count == 0

    def test_errors_are_reported(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, *_ = self.build(qapp, demo, catalog, tmp_path, latest=lambda cfg: None)
        msgs = []
        add.message.connect(lambda k, t: msgs.append(t))
        add.add("gparted")
        settle(qapp)
        assert msgs == ["unavailable:GParted Live"] and q.count == 0

    def test_no_drive(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, *_ = self.build(qapp, demo, catalog, tmp_path, detect=lambda: [])
        msgs = []
        add.message.connect(lambda k, t: msgs.append(t))
        assert not add.hasDrive
        add.add("gparted")
        assert msgs == ["nodrive"] and q.count == 0

    def test_selection_adds_only_what_is_missing(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, *_ = self.build(qapp, demo, catalog, tmp_path)
        sel = next(s for s in add.selections if s["id"] == "discover_linux")
        assert sel["count"] == 4 and sel["missing"] == 2   # Ubuntu and Fedora are on the drive
        add.addSelection("discover_linux")
        settle(qapp)
        assert sorted(r["distroId"] for r in q.model.rows()) == ["linuxmint_cinnamon", "zorin_core"]

    def test_profile_from_selection(self, qapp, prefs, demo, catalog, tmp_path):
        add, _q, _s, profiles, _m = self.build(qapp, demo, catalog, tmp_path)
        add.profileFromSelection("repair_kit")
        add.profileFromSelection("repair_kit")
        names = [r["name"] for r in profiles.model.rows()]
        assert names == ["Clé de dépanneur", "Clé de dépanneur (2)"]
        assert profiles.model.row(0)["total"] == 5

    def test_search_and_catalogue(self, qapp, prefs, demo, catalog, tmp_path):
        add, *_ = self.build(qapp, demo, catalog, tmp_path)
        add.query = "mint"
        assert add.results.row(0)["distroId"].startswith("linuxmint")
        add.query = "pare-feu"            # words of the description too
        assert {r["distroId"] for r in add.results.rows()} >= {"opnsense", "pfsense"}
        add.query = ""
        assert add.results.count == 0
        add.category = "tools"
        assert {r["distroId"] for r in add.catalogModel.rows()} == \
               {"systemrescue", "clonezilla", "gparted", "memtest86plus", "hirens"}
        add.arch = "arm64"
        assert add.catalogModel.count == 0
        add.category = ""
        assert all(r["arch"] == "arm64" for r in add.catalogModel.rows()) and add.catalogModel.count == 15
        add.category = "weird"
        assert add.category == ""

    def test_matches(self):
        cfg = {"id": "kali", "name": "Kali Linux", "category": "security",
               "summary": {"fr": "Tests d'intrusion.", "en": "Penetration testing."}}
        assert matches(cfg, "kali") and matches(cfg, "linux sécu") and matches(cfg, "INTRUSION")
        assert not matches(cfg, "windows")

    def test_version_browser(self, qapp, prefs, demo, catalog, tmp_path):
        add, q, session, *_ = self.build(qapp, demo, catalog, tmp_path)
        fedora = next(r for r in session.model.rows() if r["distroId"] == "fedora_workstation")
        add.loadVersions("fedora_workstation", fedora["path"])
        assert add.versionsState == "loading"
        settle(qapp)
        rows = add.versions.rows()
        assert add.versionsState == "done" and rows[0]["isLatest"] and rows[0]["version"] == "45"
        assert [r["stable"] for r in rows] == [True, False, True, True]
        assert [r["onDrive"] for r in rows] == [False, False, True, False]     # 44 is on the drive
        add.addVersion(3)
        assert add.versions.row(3)["state"] == "queued"
        job = q.model.row(0)
        assert job["replaces"] == fedora["path"] and job["name"] == "Fedora Workstation 43"


# --- "Créer une clé" wizard (step 5) --------------------------------------------

from gui_qt.bridge.creator import DriveCreator, drive_content, drive_name  # noqa: E402

USB = [
    {"device": "/dev/sdq", "name": "SanDisk Ultra", "sizeBytes": 64e9, "nominalGb": 64, "files": 2,
     "usedBytes": 1e9, "big": False, "mountPoint": "/media/x"},
    {"device": "/dev/sdr", "name": "Samsung T7", "sizeBytes": 1e12, "nominalGb": 1000, "files": 0,
     "usedBytes": 0.0, "big": True, "mountPoint": ""},
]
READY = {"script": "/c/ventoy-1.1.18/Ventoy2Disk.sh", "version": "1.1.18", "latest": True, "offline": False}


class TestProfilesPage:
    """V2-Profils: rules, states per ISO, editing, making a drive conform."""

    def build(self, qapp, demo, catalog, tmp_path, profiles_list):
        src = demo.drives[0]
        mount = str(tmp_path / "sandisk")
        sparse_copytree(src.drive.mount_point, mount)
        det = dc_replace(src, drive=dc_replace(src.drive, mount_point=mount))
        path = str(tmp_path / "profiles.json")
        save_profiles(profiles_list, path)
        # every download stops at once ("paused"): jobs stay in the queue
        q = DownloadQueue(fetch=FakeFetch(DownloadCancelled("x"), fail_times=10 ** 6))
        drives = DriveManager(detect=lambda: [det], watch=False)
        session = DriveSession(catalog, drives, checker=demo.check, downloads=q)
        mgr = ProfileManager(session, path, catalog=catalog, downloads=q, all_versions=demo.all_versions)
        add = AddIsos(catalog, session, q, mgr, latest=demo.latest, all_versions=demo.all_versions)
        mgr.add_isos = add
        drives.rescan()
        settle(qapp)
        return mgr, q, session, mount

    def rows(self, mgr):
        return {r["distroId"]: r for r in mgr.items.rows()}

    def profile(self):
        return Profile("Dépannage", [ProfileItem("hirens"), ProfileItem("windows11", "pinned", "25H2"),
                                     ProfileItem("ubuntu_desktop", "lts"), ProfileItem("fedora_workstation"),
                                     ProfileItem("gparted"), ProfileItem("debian", "pinned", "12.0.0")])

    def test_pin_a_precise_version_from_the_list(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, q, session, _m = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        add = mgr.add_isos
        add.pickVersionFor("ubuntu_desktop", "profile")          # "Une version précise…"
        settle(qapp)
        i = next(i for i, v in enumerate(add.versions.rows()) if v["version"] == "22.04.5")
        add.pickVersion(i)
        r = self.rows(mgr)["ubuntu_desktop"]
        assert (r["rule"], r["version"], r["target"]) == ("pinned", "22.04.5", "22.04.5")
        assert r["status"] == "outdated"                         # 24.04.3 on the drive, not the one asked
        mgr.fixItem("ubuntu_desktop")                            # downloads exactly that version
        settle(qapp)
        assert [j["name"] for j in q.model.rows()] == ["Ubuntu Desktop 22.04.5"]
        assert add.selectionItems.rowCount() == 0                # no selection was touched

    def test_states_per_iso(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, *_ = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        r = self.rows(mgr)
        assert r["windows11"]["status"] == "conform"            # "25H2" read from the file name
        assert r["ubuntu_desktop"]["status"] == "outdated"
        assert (r["ubuntu_desktop"]["localVersion"], r["ubuntu_desktop"]["target"]) == ("24.04.3", "26.04.1")
        assert r["fedora_workstation"]["status"] == "outdated"
        assert r["gparted"]["status"] == "missing" and r["gparted"]["sizeBytes"] > 0
        assert r["debian"]["status"] == "outdated"              # 13.2.0 on the drive, 12.0.0 pinned
        assert r["windows11"]["manual"] and not r["hirens"]["manual"] and r["ubuntu_desktop"]["supportsLts"] and not r["gparted"]["supportsLts"]
        cur = mgr.current
        assert (cur["conform"], cur["outdated"], cur["missing"]) == (2, 3, 1)
        assert cur["fixCount"] == 4 and cur["fixBytes"] > 0

    def test_editing(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, *_ = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        pid = mgr.newProfile("Dépannage")
        assert mgr.currentId == pid and mgr.current["name"] == "Dépannage (2)"
        mgr.addItems(["debian", "debian", "kali"])
        assert [r["distroId"] for r in mgr.items.rows()] == ["debian", "kali"]
        assert self.rows(mgr)["debian"]["status"] == "conform"
        mgr.setRule("debian", "pinned", "")                     # pinned needs a version
        assert self.rows(mgr)["debian"]["rule"] == "latest"
        mgr.setRule("debian", "pinned", self.rows(mgr)["debian"]["pinTo"])
        assert self.rows(mgr)["debian"]["version"] == "13.2.0"
        mgr.removeItem("kali")
        mgr.rename(pid, "Serveurs")
        from core.profiles import load_profiles
        saved = {p.name: p for p in load_profiles(mgr._path)}
        assert [(i.distro_id, i.rule, i.version) for i in saved["Serveurs"].items] == [("debian", "pinned", "13.2.0")]
        mgr.remove(pid)
        assert mgr.count == 1 and mgr.current["name"] == "Dépannage"

    def test_picker(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, *_ = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        mgr.pickerQuery = "gpart"
        assert [p["distroId"] for p in mgr.picker] == ["gparted"] and mgr.picker[0]["inProfile"]
        mgr.pickerQuery = "clone"
        assert not mgr.picker[0]["inProfile"]

    def test_fix_each_kind(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, q, session, mount = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        mgr.fixItem("gparted")                                  # missing, latest -> added
        mgr.fixItem("fedora_workstation")                       # outdated, latest -> updated
        mgr.fixItem("ubuntu_desktop")                           # outdated, LTS -> that version
        assert self.rows(mgr)["ubuntu_desktop"]["busy"] == "fetching"
        settle(qapp)
        jobs = {r["distroId"]: r for r in q.model.rows()}
        assert jobs["gparted"]["replaces"] == ""
        assert jobs["fedora_workstation"]["replaces"].endswith("Fedora-Workstation-Live-x86_64-44-1.7.iso")
        assert jobs["ubuntu_desktop"]["name"] == "Ubuntu Desktop 26.04.1"
        assert jobs["ubuntu_desktop"]["replaces"].endswith("ubuntu-24.04.3-desktop-amd64.iso")
        assert all(self.rows(mgr)[d]["busy"] == "queued" for d in jobs)
        mgr.fixItem("gparted")                                  # already queued: nothing more
        assert q.model.rowCount() == 3
        with patch("gui_qt.bridge.addisos.QDesktopServices.openUrl") as open_url:
            mgr.fixItem("hirens")                               # conform: nothing
            mgr.setRule("windows11", "pinned", "24H2")
            mgr.fixItem("windows11")                            # manual: its download page
        assert open_url.call_count == 1
        msgs = []
        mgr.message.connect(lambda k, t: msgs.append(t))
        mgr.fixItem("debian")                                   # 12.0.0 isn't in the version list
        settle(qapp)
        assert msgs == ["unavailable:Debian"] and q.model.rowCount() == 3

    def test_fix_all(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, q, *_ = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        with patch("gui_qt.bridge.addisos.QDesktopServices.openUrl") as open_url:
            mgr.fixAll()
            settle(qapp)
        assert open_url.call_count == 0                         # manual ones are left to the user
        assert sorted(r["distroId"] for r in q.model.rows()) == ["fedora_workstation", "gparted", "ubuntu_desktop"]
        assert mgr.current["fixCount"] == 1                     # debian 12.0.0: not downloadable here

    def test_import_export(self, qapp, prefs, demo, catalog, tmp_path):
        mgr, *_ = self.build(qapp, demo, catalog, tmp_path, [self.profile()])
        msgs = []
        mgr.message.connect(lambda k, t: msgs.append(t))
        out = tmp_path / "share"
        mgr.exportCurrent("file://" + str(out))
        assert (tmp_path / "share.ventoyprofile").exists()
        mgr.importFile(str(tmp_path / "share.ventoyprofile"))
        assert mgr.count == 2 and mgr.current["name"] == "Dépannage (2)" and mgr.current["total"] == 6
        (tmp_path / "bad.ventoyprofile").write_text("{}")
        mgr.importFile(str(tmp_path / "bad.ventoyprofile"))
        assert msgs == ["exported:share.ventoyprofile", "imported:Dépannage (2)", "import"]


class TestSearch:
    """Ctrl K palette."""

    def build(self, qapp, demo, catalog, tmp_path):
        from gui_qt.bridge.search import Search
        from gui_qt.settings import Settings
        q = DownloadQueue(fetch=FakeFetch(DownloadCancelled("x"), fail_times=10 ** 6))
        drives = DriveManager(detect=demo.detect, watch=False)
        session = DriveSession(catalog, drives, checker=demo.check, downloads=q)
        path = str(tmp_path / "profiles.json")
        save_profiles([Profile("Clé dépannage", [ProfileItem("gparted")])], path)
        profiles = ProfileManager(session, path, catalog=catalog, downloads=q)
        add = AddIsos(catalog, session, q, profiles, latest=demo.latest, all_versions=demo.all_versions)
        st = Settings(reduced_motion=False)
        search = Search(st, session, drives, catalog, add, profiles, q)
        drives.rescan()
        settle(qapp)
        return search, st, session, drives, q

    def sections(self, search):
        return [(r["section"], r["title"]) for r in search.results]

    def test_empty_query_shows_updates_and_main_actions(self, qapp, prefs, demo, catalog, tmp_path):
        search, *_ = self.build(qapp, demo, catalog, tmp_path)
        search.refresh()
        got = self.sections(search)
        assert [t for s, t in got if s == "iso"] == ["Fedora Workstation", "Manjaro KDE", "Ubuntu Desktop"]
        assert all(r["badgeKind"] == "warn" for r in search.results if r["section"] == "iso")
        assert [t for s, t in got if s == "action"][:2] == ["Vérifier les mises à jour", "Tout mettre à jour"]
        assert not [1 for s, _t in got if s in ("add", "setting", "profile", "drive")]

    def test_query_finds_every_kind(self, qapp, prefs, demo, catalog, tmp_path):
        search, *_ = self.build(qapp, demo, catalog, tmp_path)
        search.query = "ubuntu"
        sections = {s for s, _t in self.sections(search)}
        assert {"iso", "add"} <= sections
        assert "Ubuntu Desktop" not in [t for s, t in self.sections(search) if s == "add"]   # already on it
        search.query = "dépannage"
        assert ("profile", "Clé dépannage") in self.sections(search)
        search.query = "sandisk"
        assert [r for r in search.results if r["section"] == "drive"][0]["brand"] == "SanDisk"
        search.query = "sombre"
        assert ("setting", "Thème sombre") in self.sections(search)
        search.query = "p"                                     # short: start of a word only
        assert "Ubuntu Desktop" not in [t for _s, t in self.sections(search)]
        search.query = "secu"                                  # accents ignored
        plain = self.sections(search)
        search.query = "sécu"
        assert plain and plain == self.sections(search)
        search.query = "zzzz"
        assert search.results == []

    def test_activate(self, qapp, prefs, demo, catalog, tmp_path):
        search, st, session, drives, q = self.build(qapp, demo, catalog, tmp_path)

        def run(query, title):
            search.query = query
            i = next(r["index"] for r in search.results if r["title"] == title)
            return search.activate(i)

        assert run("kali", "Kali Linux") == "page:drive"
        assert session.model.row(session.selectedIndex)["distroId"] == "kali"
        assert run("sombre", "Thème sombre") == "" and st.appearance == "dark"
        assert run("anglais", "Passer en anglais (English)") == "" and st.language == "en"
        st.language = "fr"
        assert run("sons", "Couper les sons") == "" and not st.soundDone and not st.soundError
        assert run("créer", "Créer une clé Ventoy") == "create"
        assert run("débit", "Limiter le débit des téléchargements") == "page:customize-app"
        assert run("dépannage", "Clé dépannage") == "page:profiles"
        assert run("systemrescue", "SystemRescue") == ""
        settle(qapp)
        assert [r["distroId"] for r in q.model.rows()] == ["systemrescue"]
        assert search.activate(999) == ""

    def test_labels_are_translated(self, qapp, prefs, demo, catalog, tmp_path):
        from gui_qt.i18n import TRANSLATIONS
        search, st, *_ = self.build(qapp, demo, catalog, tmp_path)
        labels = [a[0] for a in search._action_specs()] + [s[0] for s in search._setting_specs()]
        st.animations = not st.animations
        st.soundDone = st.soundError = False
        labels += [s[0] for s in search._setting_specs()]
        st.language = "en"
        labels += [s[0] for s in search._setting_specs()]
        labels += ["Mise à jour dispo", "Actif", "1 ISO", "%1 ISO", "Profils", "Clé", "Réglages",
                   "Outils", "Serveur", "Sécurité", "Jeux"]
        missing = sorted({x for x in labels if x not in TRANSLATIONS["en"]})
        assert not missing, missing


class TestSounds:
    def test_play_follows_the_settings(self, qapp, prefs):
        from gui_qt.sounds import Sounds
        now = [0.0]
        heard = []
        q = DownloadQueue()
        snd = Sounds(q, player=heard.append, clock=lambda: now[0])
        snd.play("done")
        snd.play("done")                     # twice within a second: once
        now[0] += 2
        snd.play("error")
        prefs.set_key("sound_done", False)
        now[0] += 2
        snd.play("done")                     # switched off
        snd.preview("done")                  # the toggle lets you hear it anyway
        snd.play("nope")
        assert heard == ["done", "error", "done"]

    def test_downloads_trigger_sounds(self, qapp, prefs, tmp_path):
        from gui_qt.sounds import Sounds
        heard = []
        q = DownloadQueue(fetch=FakeFetch())
        Sounds(q, player=heard.append)
        q.enqueue("A", "http://x/a", str(tmp_path / "a.iso"))
        run_queue(qapp)
        q2 = DownloadQueue(fetch=FakeFetch(NotEnoughSpace(10, 1), fail_times=1))
        Sounds(q2, player=heard.append)
        q2.enqueue("B", "http://x/b", str(tmp_path / "b.iso"))
        run_queue(qapp)
        assert heard == ["done", "error"]

    def test_system_player(self, monkeypatch):
        from gui_qt import sounds
        calls = []
        monkeypatch.setattr(sounds.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
        found = {"/usr/bin/paplay"}
        which = lambda name: next((p for p in found if p.endswith("/" + name)), None)
        sounds.system_player("linux", which)("/x/done.wav")
        assert calls[-1][0] == "/usr/bin/paplay" and calls[-1][-1] == "/x/done.wav"
        found.add("/usr/bin/pw-play")                    # PipeWire first
        sounds.system_player("linux", which)("/x/done.wav")
        assert calls[-1][0] == "/usr/bin/pw-play"
        assert sounds.system_player("linux", lambda _n: None) is None    # silent, no error

    def test_sound_files_exist(self):
        from gui_qt.sounds import SOUNDS_DIR
        import wave
        for name in ("done.wav", "error.wav"):
            with wave.open(os.path.join(SOUNDS_DIR, name)) as w:
                assert w.getnchannels() == 1 and 0.2 < w.getnframes() / w.getframerate() < 1.5


class FakeInstall:
    def __init__(self, ok=True, output="", lines=("Create partitions ...", "writing data to disk ...",
                                                    "sync data ...", "Install Ventoy to x successfully finished.")):
        self.ok, self.output, self.lines, self.calls = ok, output, lines, []

    def __call__(self, device, script, options, on_line):
        self.calls.append((device, script, options))
        for line in self.lines:
            on_line(line)
        return self.ok, self.output


class TestDriveCreator:
    def build(self, qapp, demo=None, catalog=None, install=None, prepare=None, usb=USB, tmp_path=None,
              new_drive=True):
        detected = list(demo.drives[:1]) if demo else []
        drives = DriveManager(detect=lambda: list(detected), watch=False) if demo else None
        inst = install or FakeInstall()

        def install_and_plug(*a):
            res = inst(*a)
            if demo and new_drive and res[0]:
                detected.append(demo.drives[2])   # "the new drive" shows up
            return res
        session = profiles = add = None
        if demo:
            q = DownloadQueue(fetch=FakeFetch())
            session = DriveSession(catalog, drives, checker=demo.check, downloads=q)
            profiles = ProfileManager(session, str(tmp_path / "profiles.json"))
            add = AddIsos(catalog, session, q, profiles, latest=demo.latest, all_versions=demo.all_versions)
            drives.rescan()
            settle(qapp)
        c = DriveCreator(drives, session, add, profiles, catalog, scan=lambda: [dict(r) for r in usb],
                         prepare=prepare or (lambda ctx: dict(READY)), install=install_and_plug,
                         mount=lambda d: None)
        c.start()
        settle(qapp)
        return c, inst, drives, profiles, add

    def test_steps_and_guards(self, qapp):
        c, inst, *_ = self.build(qapp)
        assert c.isOpen and c.step == 1 and c.usbDrives.count == 2 and c.device == ""
        c.next()
        assert c.step == 1                       # no drive picked
        c.pick("/dev/nope")
        assert c.device == ""
        c.pick("/dev/sdq")
        c.next()
        assert c.step == 2 and c.ventoy["state"] == "ready" and c.ventoy["version"] == "1.1.18"
        c.after = "profile"
        assert not c.canNext                     # which profile?
        c.after = "weird"
        assert c.after == "profile"
        c.after = "none"
        c.next()
        assert c.step == 3 and not c.canNext     # "J'ai compris" not ticked
        c.next()
        assert c.step == 3 and inst.calls == []
        c.ack = True
        c.back()
        assert c.step == 2 and not c.ack         # going back un-ticks it
        c.next()
        c.ack = True
        c.gpt = True                             # changing a setting un-ticks it too
        assert not c.ack

    def test_install_passes_the_options(self, qapp):
        c, inst, *_ = self.build(qapp)
        c.pick("/dev/sdq")
        c.next()
        c.label = 'Clé "atelier" très longue'
        c.secureBoot = False
        c.reserveGb = 2
        c.next()
        assert c.label == "Clé atelier trè"         # no quotes, 15 characters
        assert c.command == "Ventoy2Disk.sh -i -r 2048 -S -L \"Clé atelier trè\" /dev/sdq"
        c.ack = True
        c.next()
        assert c.step == 4
        settle(qapp)
        device, script, opts = inst.calls[0]
        assert (device, script) == ("/dev/sdq", READY["script"])
        assert (opts.label, opts.gpt, opts.secure_boot, opts.reserve_mb) == ("Clé atelier trè", False, False, 2048)
        assert c.step == 5 and c.result == "ok"   # no drive manager: nothing to wait for
        assert "writing data to disk" in c.log and c.log.startswith("$ Ventoy2Disk.sh")

    def test_start_never_resets_a_running_install(self, qapp):
        c, *_ = self.build(qapp)
        c.pick("/dev/sdq")
        c.next(); c.next()
        c.ack = True
        c._step, c._result = 4, ""     # as during the installation
        c.start(); c.close()
        assert c.step == 4 and c.isOpen

    @pytest.mark.parametrize("output,kind", [
        ("verify", "verify"),
        ("Error executing command as another user: Request dismissed", "auth"),
        ("Impossible de démonter /dev/sdq1 (occupé).", "busy"),
        ("/dev/sdq already contains a Ventoy with GPT partition style", "already"),
        ("No enough space in disk /dev/sdq", "other"),
    ])
    def test_failures(self, qapp, output, kind):
        c, *_ = self.build(qapp, install=FakeInstall(ok=False, output=output, lines=()))
        c.pick("/dev/sdq"); c.next(); c.next()
        c.ack = True
        c.next()
        settle(qapp)
        assert c.step == 4 and c.result == "failed" and c.error == kind
        c.start()                                    # "Réessayer"
        settle(qapp)
        assert c.step == 1 and c.result == ""

    def test_ventoy_unavailable_blocks_step_2(self, qapp):
        c, *_ = self.build(qapp, prepare=lambda ctx: {"script": "", "version": ""})
        c.pick("/dev/sdq"); c.next()
        assert c.ventoy["state"] == "error" and not c.canNext

    def test_new_drive_is_selected_and_filled_from_profile(self, qapp, prefs, demo, catalog, tmp_path):
        c, inst, drives, profiles, add = self.build(qapp, demo, catalog, tmp_path=tmp_path)
        pid = profiles.create("Mix", ["windows11", "systemrescue", "gparted"])
        c.pick("/dev/sdq"); c.next()
        names = {p["name"]: p for p in c.profileList}
        assert names["Mix"]["count"] == 2            # Windows is downloaded by hand
        c.profile = pid
        c.after = "profile"
        c.label = "Atelier"
        c.next()
        c.ack = True
        with patch("gui_qt.bridge.addisos.QDesktopServices.openUrl") as open_url:
            c.next()
            settle(qapp, 8)
        assert c.step == 5 and c.result == "ok"
        assert drives.current["driveId"] == demo.drives[2].id and drives.current["name"] == "Atelier"
        assert not open_url.called
        queued = sorted(r["distroId"] for r in add.downloads.model.rows()) if hasattr(add, "downloads") else None
        assert queued == ["gparted", "systemrescue"]

    def test_drive_that_does_not_come_back(self, qapp, prefs, demo, catalog, tmp_path):
        import gui_qt.bridge.creator as cr
        with patch.object(cr, "WAIT_DRIVE_MS", 3000):
            c, *_ = self.build(qapp, demo, catalog, tmp_path=tmp_path, new_drive=False)
            c._wait.setInterval(50)
            c.pick("/dev/sdq"); c.next(); c.next()
            c.ack = True
            c.next()
            import time
            end = time.monotonic() + 8
            while c.step != 5 and time.monotonic() < end:
                time.sleep(0.02)
                settle(qapp, 1)
        assert c.step == 5 and c.result == "replug"


def test_drive_name_and_content(tmp_path):
    from core.ventoy_installer import UsbDrive
    assert drive_name(UsbDrive("/dev/sdc", "sdc", 1, label="CLE USB", model="VendorCo ProductCode")) == "CLE USB"
    assert drive_name(UsbDrive("/dev/sdc", "sdc", 1, model="SanDisk Ultra")) == "SanDisk Ultra"
    assert drive_content([]) == (-1, 0.0)
    (tmp_path / "a.zip").write_bytes(b"x" * 100)
    (tmp_path / ".Trash-1000").mkdir()
    assert drive_content([str(tmp_path)]) == (1, 100.0)
