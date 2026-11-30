"""Unit tests for core/ventoy_installer.py (cached Ventoy re-verification)"""

import hashlib
import io
import os
import sys
import shutil
import tarfile
import tempfile
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import core.ventoy_installer as vi


VERSION = "1.1.05"


@pytest.fixture
def cache_dir():
    d = tempfile.mkdtemp()
    with patch.object(vi, "_VENTOY_CACHE_DIR", d), \
         patch.object(vi.platform, "system", return_value="Linux"):
        yield d
    shutil.rmtree(d, ignore_errors=True)


def _make_cached_release(cache_dir: str, script_body: bytes = b"#!/bin/sh\necho ok\n") -> str:
    """Builds a cached release the way download_ventoy() leaves it: the
    archive plus its extracted ventoy-<version>/ folder. Returns the
    archive's SHA256."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo(f"ventoy-{VERSION}/Ventoy2Disk.sh")
        info.size = len(script_body)
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(script_body))
    data = buf.getvalue()
    archive = os.path.join(cache_dir, f"ventoy-{VERSION}-linux.tar.gz")
    with open(archive, "wb") as f:
        f.write(data)
    extracted = os.path.join(cache_dir, f"ventoy-{VERSION}")
    os.makedirs(extracted)
    with open(os.path.join(extracted, "Ventoy2Disk.sh"), "wb") as f:
        f.write(script_body)
    return hashlib.sha256(data).hexdigest()


class TestFindCachedVentoy:
    def test_found_when_archive_is_cached(self, cache_dir):
        _make_cached_release(cache_dir)
        script = vi.find_cached_ventoy()
        assert script == os.path.join(cache_dir, f"ventoy-{VERSION}", "Ventoy2Disk.sh")

    def test_ignored_when_archive_is_missing(self, cache_dir):
        """A cache left by a build that deleted the archive can't be
        re-verified, so it must not be offered for install."""
        _make_cached_release(cache_dir)
        os.remove(os.path.join(cache_dir, f"ventoy-{VERSION}-linux.tar.gz"))
        assert vi.find_cached_ventoy() is None


class TestPrepareVerifiedVentoy:
    def test_system_install_is_returned_unchanged(self, cache_dir):
        assert vi.prepare_verified_ventoy("/usr/share/ventoy/Ventoy2Disk.sh") == \
            ("/usr/share/ventoy/Ventoy2Disk.sh", None)

    def test_cached_copy_runs_from_fresh_extraction(self, cache_dir):
        sha = _make_cached_release(cache_dir)
        cached_script = vi.find_cached_ventoy()
        # Tampering with the extracted copy must have no effect: only the
        # verified archive is used
        with open(cached_script, "wb") as f:
            f.write(b"#!/bin/sh\nrm -rf /\n")
        with patch.object(vi, "_fetch_ventoy_checksum", return_value=sha):
            script, tmp_dir = vi.prepare_verified_ventoy(cached_script)
        try:
            assert not script.startswith(cache_dir)
            assert script.startswith(tmp_dir)
            with open(script, "rb") as f:
                assert f.read() == b"#!/bin/sh\necho ok\n"
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_tampered_archive_is_rejected(self, cache_dir):
        _make_cached_release(cache_dir)
        with patch.object(vi, "_fetch_ventoy_checksum", return_value="0" * 64):
            assert vi.prepare_verified_ventoy(vi.find_cached_ventoy()) is None

    def test_offline_is_rejected(self, cache_dir):
        _make_cached_release(cache_dir)
        with patch.object(vi, "_fetch_ventoy_checksum", return_value=None):
            assert vi.prepare_verified_ventoy(vi.find_cached_ventoy()) is None


class TestInstallMessagesFollowUiLanguage:
    def test_unmount_failure_is_translated(self):
        from core import i18n
        try:
            i18n.set_language("en")
            with patch.object(vi.platform, "system", return_value="Linux"), \
                 patch.object(vi.os, "chmod"), \
                 patch.object(vi, "_unmount_device_linux", return_value=["/dev/sdb1"]):
                ok, msg = vi.install_ventoy("/dev/sdb", "/x/Ventoy2Disk.sh")
        finally:
            i18n.set_language("fr")
        assert not ok
        assert msg.startswith("Could not unmount /dev/sdb1 (busy).")


def test_ansi_color_codes_are_stripped_from_install_output():
    from unittest.mock import MagicMock
    colored = "\x1b[33mAttention:\x1b[0m\n\x1b[32mInstall Ventoy to /dev/sdb successfully finished.\x1b[0m\n"
    with patch.object(vi.platform, "system", return_value="Linux"), \
         patch.object(vi.os, "chmod"), \
         patch.object(vi, "_unmount_device_linux", return_value=[]), \
         patch.object(vi.shutil, "which", return_value="/usr/bin/pkexec"), \
         patch.object(vi.subprocess, "run",
                      return_value=MagicMock(returncode=0, stdout=colored, stderr="")):
        ok, out = vi.install_ventoy("/dev/sdb", "/x/Ventoy2Disk.sh")
    assert ok
    assert out == "Attention:\nInstall Ventoy to /dev/sdb successfully finished.\n"


# --- "Créer une clé" wizard additions (step 5) -------------------------------------

class TestInstallOptions:
    def test_defaults_match_ventoy(self):
        assert vi.install_option_args(vi.InstallOptions(), "Linux") == ["-s", "-L", "Ventoy"]
        assert vi.install_option_args(None, "Linux") == []

    def test_all_options_linux(self):
        opts = vi.InstallOptions(label="Ma clé", gpt=True, secure_boot=False, reserve_mb=2048)
        assert vi.install_option_args(opts, "Linux") == ["-g", "-r", "2048", "-S", "-L", "Ma clé"]

    def test_update_keeps_layout_and_name(self):
        opts = vi.InstallOptions(label="X", gpt=True, reserve_mb=10)
        assert vi.install_option_args(opts, "Linux", update=True) == ["-s"]

    def test_windows(self):
        opts = vi.InstallOptions(gpt=True, secure_boot=False, reserve_mb=512)
        assert vi.install_option_args(opts, "Windows") == ["/GPT", "/R:512", "/NOSB"]
        assert vi.install_option_args(vi.InstallOptions(), "Windows") == []

    @pytest.mark.parametrize("raw,clean", [
        ("", "Ventoy"), ("  ", "Ventoy"), ("Clé atelier", "Clé atelier"),
        ('a/b:c*"d', "abcd"), ("x" * 30, "x" * 15), ("tab\there", "tabhere"),
    ])
    def test_label_is_cleaned(self, raw, clean):
        assert vi.clean_label(raw) == clean

    def test_negative_reserve(self):
        assert vi.InstallOptions(reserve_mb=-5).reserve_mb == 0


@pytest.mark.parametrize("line,phase", [
    ("Create partitions on /dev/sdc by parted in MBR style ...", "partition"),
    ("Format partition 1 /dev/sdc1 ...", "partition"),
    ("writing data to disk ...", "write"),
    ("sync data ...", "verify"),
    ("esp partition processing ...", "verify"),
    ("Install Ventoy to /dev/sdc successfully finished.", "done"),
    ("Disk : /dev/sdc", None),
])
def test_install_phase(line, phase):
    assert vi.install_phase(line) == phase


class TestStreamingInstall:
    def fake_script(self, tmp_path, body):
        script = tmp_path / "Ventoy2Disk.sh"
        script.write_text("#!/bin/sh\n" + body)
        script.chmod(0o755)
        return str(script)

    def run(self, tmp_path, body, options=None):
        script = self.fake_script(tmp_path, body)
        lines = []
        # "sudo" stands for the elevation tool: replaced by "env", which just runs the script
        with patch.object(vi.platform, "system", return_value="Linux"), \
             patch.object(vi, "_unmount_device_linux", return_value=[]), \
             patch.object(vi.shutil, "which", side_effect=lambda c: "/usr/bin/" + c if c == "sudo" else None), \
             patch.object(vi.subprocess, "Popen", side_effect=lambda cmd, **kw: _popen(["env"] + cmd[1:], **kw)):
            ok, out = vi.install_ventoy("/dev/sdq", script, options=options, on_line=lines.append)
        return ok, out, lines

    def test_lines_come_one_by_one_and_answers_are_given(self, tmp_path):
        body = ('echo "args: $*"\nread a; echo "got $a"\nread b; echo "got $b"\n'
                'printf "\\033[32mInstall Ventoy to $3 successfully finished.\\033[0m\\n"\n')
        ok, out, lines = self.run(tmp_path, body, vi.InstallOptions(label="Test"))
        assert ok
        assert lines[0] == "umount /dev/sdq … ok"
        assert lines[1] == "args: -i -s -L Test /dev/sdq"
        assert lines[2:4] == ["got y", "got y"]
        assert lines[-1].endswith("successfully finished.")   # colors stripped
        assert "args:" in out

    def test_failure_exit_code(self, tmp_path):
        ok, out, lines = self.run(tmp_path, 'echo "No enough space in disk"\nexit 1\n')
        assert not ok and "No enough space" in out


_REAL_POPEN = vi.subprocess.Popen


def _popen(cmd, **kw):
    return _REAL_POPEN(cmd, **kw)


def test_superfloppy_mount_point_is_seen():
    """A stick formatted without partition table is mounted itself: its
    mount point must be reported (it was missed, the content looked empty)."""
    import json
    from unittest.mock import MagicMock
    out = json.dumps({"blockdevices": [
        {"name": "sdc", "size": 15728640000, "type": "disk", "hotplug": True, "label": "CLE USB",
         "mountpoints": ["/media/u/CLE USB"], "vendor": "VendorCo", "model": "ProductCode"},
        {"name": "sdd", "size": 64000000000, "type": "disk", "hotplug": True, "label": None,
         "mountpoints": [None], "vendor": "SanDisk ", "model": "Ultra",
         "children": [{"name": "sdd1", "mountpoints": ["/media/u/DATA"]}]},
        {"name": "nvme0n1", "size": 10 ** 12, "type": "disk", "hotplug": False},
    ]})
    with patch.object(vi.subprocess, "run", return_value=MagicMock(returncode=0, stdout=out)), \
         patch("core.ventoy_scanner._is_ventoy_mount", return_value=False):
        drives = vi._find_usb_linux(exclude_ventoy=True)
    assert [(d.device, d.mountpoints, d.model) for d in drives] == [
        ("/dev/sdc", ["/media/u/CLE USB"], "VendorCo ProductCode"),
        ("/dev/sdd", ["/media/u/DATA"], "SanDisk Ultra"),
    ]
