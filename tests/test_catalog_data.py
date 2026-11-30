"""Checks of what step 4 added to data/distros.json (descriptions, levels,
needs, ready-made selections) and of the single-distro version lookups
added to core/version_checker.py."""

import json
import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import version_checker as vc  # noqa: E402
from sources.base import VersionInfo  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = json.load(open(os.path.join(ROOT, "data", "distros.json"), encoding="utf-8"))
IDS = {d["id"] for d in DB["distros"]}
QML_ICONS = {"wrench", "linux", "window", "server", "shield", "gamepad", "layers"}


@pytest.mark.parametrize("distro", DB["distros"], ids=lambda d: d["id"])
def test_every_distro_has_a_summary_and_a_level(distro):
    assert distro["level"] in ("beginner", "intermediate", "advanced")
    for lang in ("fr", "en"):
        text = distro["summary"][lang]
        assert 10 <= len(text) <= 140 and text.endswith("."), (lang, text)


def test_needs_and_selections_reference_real_distros():
    assert [n["id"] for n in DB["needs"]] == ["repair", "linux", "windows", "server", "security", "gaming"]
    for group in DB["needs"] + DB["selections"]:
        assert group["items"] and set(group["items"]) <= IDS
        assert group["label"]["fr"] and group["label"]["en"]
        assert group["icon"] in QML_ICONS


def test_distro_needs_match_the_need_lists():
    for d in DB["distros"]:
        for need in d.get("needs", []):
            assert d["id"] in next(n["items"] for n in DB["needs"] if n["id"] == need)


def test_existing_fields_untouched():
    # the scanner/checkers only read these: they must still be there for all
    for d in DB["distros"]:
        assert {"id", "name", "category", "filename_patterns", "checker"} <= set(d)


class FakeChecker:
    def __init__(self, variant=None, arch="amd64"):
        self.variant, self.arch = variant, arch

    def get_latest_version(self):
        return VersionInfo("2.0", "https://x/a-2.0.iso", "a-2.0.iso")

    def get_all_versions(self):
        return [self.get_latest_version(), None, VersionInfo("1.0", "https://x/a-1.0.iso", "a-1.0.iso")]


class BrokenChecker(FakeChecker):
    def get_latest_version(self):
        raise ConnectionError("offline")

    def get_all_versions(self):
        raise ConnectionError("offline")


class TestSingleDistroLookups:
    @pytest.fixture(autouse=True)
    def registry(self):
        with patch.dict(vc._CHECKER_REGISTRY, {"fake": FakeChecker, "broken": BrokenChecker}), \
             patch.object(vc, "_load_checkers"):
            yield

    def test_checker_gets_variant_and_arch(self):
        c = vc.get_checker({"checker": "fake", "checker_variant": "kde", "checker_arch": "arm64"})
        assert (c.variant, c.arch) == ("kde", "arm64")
        assert vc.get_checker({"checker": "nope"}) is None

    def test_latest_and_all(self):
        assert vc.fetch_latest({"checker": "fake"}).version == "2.0"
        assert [v.version for v in vc.fetch_all_versions({"checker": "fake"})] == ["2.0", "1.0"]

    def test_failures_return_empty(self):
        assert vc.fetch_latest({"id": "x", "checker": "broken"}) is None
        assert vc.fetch_all_versions({"id": "x", "checker": "broken"}) == []
        assert vc.fetch_latest({"checker": "nope"}) is None
