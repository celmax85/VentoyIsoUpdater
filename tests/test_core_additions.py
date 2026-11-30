"""Tests for what the Qt interface added to core/: drive hardware identity
(core.ventoy_scanner) and file checksums (core.iso_manager)."""

import hashlib
import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import iso_manager, ventoy_scanner as vs  # noqa: E402
from core.ventoy_scanner import DriveHardware  # noqa: E402


class TestNominalSize:
    @pytest.mark.parametrize("size,expected", [
        (0, 0), (-5, 0),
        (61_530_000_000, 64),     # what a "64 GB" stick really holds
        (64_000_000_000, 64),
        (31_000_000_000, 32),
        (15_500_000_000, 16),
        (128_000_000_000, 128),
        (1_000_204_886_016, 1000),
    ])
    def test_values(self, size, expected):
        assert vs.nominal_size_gb(size) == expected


class TestDisplayName:
    def test_vendor_and_size(self):
        hw = DriveHardware("id", vendor="SanDisk", model="Ultra", disk_size=61_530_000_000)
        assert vs.drive_display_name(hw, "Ventoy") == "SanDisk 64 GB"

    def test_generic_vendor_falls_back_to_model_then_label(self):
        assert vs.drive_brand(DriveHardware("id", vendor="VendorCo", model="ProductCode"), "Ventoy") == "Ventoy"
        assert vs.drive_brand(DriveHardware("id", vendor="USB", model="Cruzer Blade"), "Ventoy") == "Cruzer"

    def test_terabytes(self):
        hw = DriveHardware("id", vendor="Samsung", disk_size=2_000_000_000_000)
        assert vs.drive_display_name(hw, "") == "Samsung 2 TB"


def _run(outputs):
    """Fake subprocess.run answering by command name."""
    def run(cmd, **_kw):
        key = cmd[0] if cmd[0] != "lsblk" else ("lsblk-d" if "-d" in cmd else "lsblk")
        out = outputs.get(key)
        if out is None:
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout=out, stderr="")
    return run


class TestHardwareLinux:
    def test_full_identity(self):
        outputs = {
            "findmnt": "/dev/sdc1\n",
            "lsblk": json.dumps({"blockdevices": [{"name": "sdc1", "uuid": "4E21-0000", "pkname": "sdc"}]}),
            "lsblk-d": json.dumps({"blockdevices": [
                {"vendor": "SanDisk ", "model": "Ultra", "size": 61530000000, "hotplug": True, "rm": True}]}),
        }
        with patch.object(vs.platform, "system", return_value="Linux"), \
             patch.object(vs.subprocess, "run", side_effect=_run(outputs)):
            hw = vs.get_drive_hardware("/media/u/Ventoy")
        assert hw == DriveHardware("4E21-0000", "SanDisk", "Ultra", 61530000000, True)

    def test_not_a_block_device_falls_back_to_mount_point(self):
        with patch.object(vs.platform, "system", return_value="Linux"), \
             patch.object(vs.subprocess, "run", side_effect=_run({"findmnt": "tmpfs\n"})):
            hw = vs.get_drive_hardware("/tmp/x/")
        assert hw.volume_id == os.path.normpath("/tmp/x/") and hw.vendor == ""

    def test_tools_missing_never_raise(self):
        def boom(*_a, **_k):
            raise FileNotFoundError("lsblk")
        with patch.object(vs.platform, "system", return_value="Linux"), \
             patch.object(vs.subprocess, "run", side_effect=boom):
            assert vs.get_drive_hardware("/media/x").volume_id == "/media/x"


class TestHardwareWindows:
    def test_identity_from_powershell(self):
        data = [{"Id": "\\\\?\\Volume{abc}\\", "Name": "Kingston DataTraveler", "Size": 32000000000, "Bus": "USB"}]
        with patch.object(vs.platform, "system", return_value="Windows"), \
             patch.object(vs, "run_powershell_json", return_value=data):
            hw = vs.get_drive_hardware("E:\\")
        assert (hw.volume_id, hw.vendor, hw.model, hw.removable) == \
               ("\\\\?\\Volume{abc}\\", "Kingston", "DataTraveler", True)

    def test_powershell_failure(self):
        with patch.object(vs.platform, "system", return_value="Windows"), \
             patch.object(vs, "run_powershell_json", return_value=None):
            assert vs.get_drive_hardware("E:\\").volume_id == os.path.normpath("E:\\")


class TestChecksum:
    def test_matches_hashlib(self, tmp_path):
        f = tmp_path / "a.iso"
        f.write_bytes(os.urandom(300_000))
        for algo in ("sha256", "sha512", "sha1", "md5"):
            assert iso_manager.compute_checksum(str(f), algo, chunk_size=4096) == \
                   hashlib.new(algo, f.read_bytes()).hexdigest()

    def test_progress_and_cancel(self, tmp_path):
        f = tmp_path / "a.iso"
        f.write_bytes(b"x" * 10_000)
        seen = []
        iso_manager.compute_checksum(str(f), progress=lambda d, t: seen.append((d, t)), chunk_size=4096)
        assert seen[-1] == (10_000, 10_000) and len(seen) == 3
        assert iso_manager.compute_checksum(str(f), cancelled=lambda: True) is None

    def test_algo_spelling_and_rejection(self, tmp_path):
        f = tmp_path / "a.iso"
        f.write_bytes(b"x")
        assert iso_manager.compute_checksum(str(f), "SHA-256") == hashlib.sha256(b"x").hexdigest()
        with pytest.raises(ValueError):
            iso_manager.compute_checksum(str(f), "crc32")

    def test_checksum_matches(self):
        assert iso_manager.checksum_matches("ABCD", " sha256:abcd ")
        assert not iso_manager.checksum_matches("abcd", "abce")
        assert not iso_manager.checksum_matches(None, "abcd")
        assert not iso_manager.checksum_matches("abcd", "")
