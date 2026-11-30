"""Tests for core/profiles.py"""

import json
import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import profiles as p  # noqa: E402
from core.profiles import DriveIso, Profile, ProfileItem  # noqa: E402


@pytest.fixture
def prefs_dir(tmp_path):
    with patch("core.preferences._PREFS_DIR", tmp_path / "cfg"), \
         patch("core.preferences._PREFS_FILE", tmp_path / "cfg" / "prefs.json"):
        yield tmp_path / "cfg"


class TestModel:
    def test_item_validation(self):
        with pytest.raises(ValueError):
            ProfileItem("")
        with pytest.raises(ValueError):
            ProfileItem("debian", rule="nightly")
        with pytest.raises(ValueError):
            ProfileItem("debian", rule="pinned")          # no version
        assert ProfileItem("debian", "pinned", "13.2.0").version == "13.2.0"

    def test_profile_needs_a_name(self):
        with pytest.raises(ValueError):
            Profile("   ")
        assert Profile("  Dépannage ").name == "Dépannage"

    def test_round_trip_dict(self):
        prof = Profile("Serveurs", [ProfileItem("debian"), ProfileItem("proxmox", "pinned", "9.1-1")])
        again = Profile.from_dict(prof.to_dict())
        assert again == prof

    def test_from_dict_ignores_unknown_item_keys(self):
        prof = Profile.from_dict({"name": "X", "items": [{"distro_id": "debian", "evil": 1}, "junk"]})
        assert prof.items == [ProfileItem("debian")]


class TestStorage:
    def test_missing_file_gives_empty_list(self, prefs_dir):
        assert p.load_profiles() == []

    def test_saved_next_to_preferences(self, prefs_dir):
        p.save_profiles([Profile("A", [ProfileItem("debian")])])
        assert (prefs_dir / "profiles.json").is_file()
        assert [x.name for x in p.load_profiles()] == ["A"]

    def test_corrupt_file_gives_empty_list(self, prefs_dir):
        prefs_dir.mkdir(parents=True)
        (prefs_dir / "profiles.json").write_text("{not json")
        assert p.load_profiles() == []

    def test_invalid_entries_are_skipped(self, prefs_dir):
        prefs_dir.mkdir(parents=True)
        (prefs_dir / "profiles.json").write_text(json.dumps({"profiles": [
            {"name": "ok", "items": [{"distro_id": "debian"}]},
            {"name": "", "items": []},
            {"name": "bad rule", "items": [{"distro_id": "x", "rule": "?"}]},
        ]}))
        assert [x.name for x in p.load_profiles()] == ["ok"]

    def test_export_import(self, tmp_path):
        prof = Profile("Découverte", [ProfileItem("ubuntu_desktop"), ProfileItem("fedora_workstation")])
        path = str(tmp_path / ("decouverte" + p.PROFILE_EXTENSION))
        p.export_profile(prof, path)
        imported = p.import_profile(path)
        assert imported.name == prof.name and imported.items == prof.items
        assert imported.id != prof.id   # importing never overwrites

    def test_import_rejects_other_json(self, tmp_path):
        path = tmp_path / "x.ventoyprofile"
        path.write_text(json.dumps({"name": "x", "items": []}))
        with pytest.raises(ValueError):
            p.import_profile(str(path))


class TestCompare:
    PROFILE = Profile("P", [
        ProfileItem("ubuntu_desktop"),
        ProfileItem("debian"),
        ProfileItem("proxmox", "pinned", "9.1-1"),
        ProfileItem("gparted"),
    ])

    def test_states(self):
        isos = [
            DriveIso("ubuntu_desktop", "24.04.3", outdated=True),
            DriveIso("debian", "13.2.0"),
            DriveIso("proxmox", "9.0-1"),
            DriveIso(None, None),
        ]
        cmp = p.compare(self.PROFILE, isos)
        assert [i.distro_id for i in cmp.conform] == ["debian"]
        assert [i.distro_id for i in cmp.outdated] == ["ubuntu_desktop", "proxmox"]
        assert [i.distro_id for i in cmp.missing] == ["gparted"]
        assert cmp.state == "warn"

    def test_any_up_to_date_copy_is_conform(self):
        isos = [DriveIso("ubuntu_desktop", "24.04", True), DriveIso("ubuntu_desktop", "26.04", False)]
        cmp = p.compare(Profile("P", [ProfileItem("ubuntu_desktop")]), isos)
        assert cmp.state == "ok"

    def test_absent(self):
        assert p.compare(self.PROFILE, [DriveIso("kali", "2026.3")]).state == "absent"

    def test_all_conform(self):
        prof = Profile("P", [ProfileItem("debian"), ProfileItem("proxmox", "pinned", "9.1-1")])
        isos = [DriveIso("debian", "13.2.0"), DriveIso("proxmox", "9.1-1", outdated=True)]
        assert p.compare(prof, isos).state == "ok"   # pinned ignores "newer exists"


# --- step 7: versions, LTS, per-ISO states ------------------------------------------

from core.profiles import (  # noqa: E402
    DriveIso as _DI, comparison_from_statuses, is_lts, item_statuses, newest_lts,
    supports_lts, target_version, version_key,
)


def test_version_key_orders_naturally():
    assert version_key("24.04.3") < version_key("26.04.1")
    assert version_key("1.7.0-8") < version_key("1.7.0-10")
    assert version_key("9") < version_key("10")
    assert version_key(None) == ()


def test_lts_rules():
    assert supports_lts("ubuntu_desktop") and supports_lts("kubuntu") and supports_lts("debian")
    assert not supports_lts("fedora_workstation") and not supports_lts("gparted")
    assert is_lts("ubuntu_desktop", "24.04.3") and is_lts("ubuntu_desktop", "26.04")
    assert not is_lts("ubuntu_desktop", "25.04") and not is_lts("ubuntu_desktop", "25.10")
    assert not is_lts("ubuntu_desktop", "23.04.1") and is_lts("popos_intel", "24.04")
    assert is_lts("linuxmint_cinnamon", "22.2") and not is_lts("fedora_workstation", "45")
    assert newest_lts("ubuntu_desktop", ["26.10", "26.04.1", "25.10", "24.04.3"]) == "26.04.1"
    assert newest_lts("fedora_workstation", ["45"]) is None


def test_target_version():
    assert target_version(ProfileItem("ubuntu_desktop"), "26.10") == "26.10"
    assert target_version(ProfileItem("ubuntu_desktop", "lts"), "26.10", "26.04.1") == "26.04.1"
    assert target_version(ProfileItem("ubuntu_desktop", "lts"), "26.04.1") == "26.04.1"   # latest is an LTS
    assert target_version(ProfileItem("ubuntu_desktop", "lts"), "26.10") is None
    assert target_version(ProfileItem("debian", "pinned", "12.8.0"), "13.2.0") == "12.8.0"


def test_item_statuses():
    prof = Profile("P", [
        ProfileItem("ubuntu_desktop", "lts"), ProfileItem("windows11", "pinned", "25H2"),
        ProfileItem("debian", "pinned", "12.8.0"), ProfileItem("fedora_workstation"),
        ProfileItem("gparted"),
    ])
    isos = [
        _DI("ubuntu_desktop", "24.04.3", True), _DI("ubuntu_desktop", "22.04.5", True),
        _DI("windows11", None, False, "Win11_25H2_French_x64.iso"),
        _DI("debian", "13.2.0", False), _DI("fedora_workstation", "45", False),
    ]
    st = {s.item.distro_id: s for s in item_statuses(prof, isos, {"ubuntu_desktop": "26.10"},
                                                      {"ubuntu_desktop": "26.04.1"})}
    assert (st["ubuntu_desktop"].status, st["ubuntu_desktop"].local_version, st["ubuntu_desktop"].target) == \
        ("outdated", "24.04.3", "26.04.1")
    assert st["windows11"].status == "conform" and st["windows11"].local_version == "25H2"
    assert (st["debian"].status, st["debian"].local_version) == ("outdated", "13.2.0")
    assert st["fedora_workstation"].status == "conform" and st["gparted"].status == "missing"
    cmp = comparison_from_statuses(st.values())
    assert (len(cmp.conform), len(cmp.outdated), len(cmp.missing)) == (2, 2, 1) and cmp.state == "warn"
    # an LTS already newer than the target is fine
    st2 = item_statuses(prof, [_DI("ubuntu_desktop", "26.04.1", True)], lts={"ubuntu_desktop": "26.04.1"})
    assert st2[0].status == "conform"


def test_pinned_version_in_file_name_is_a_whole_token():
    prof = Profile("P", [ProfileItem("windows11", "pinned", "25H2")])
    assert p.compare(prof, [_DI("windows11", None, False, "Win11_25H2x_French.iso")]).outdated
    assert p.compare(prof, [_DI("windows11", None, False, "win11_25h2_french.iso")]).conform
