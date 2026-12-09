"""Shared test setup."""

import os
from unittest.mock import patch

import pytest


def quick_hash(path, algo="sha256", progress=None, cancelled=None):
    """Stands in for the checksum of the (sparse, multi-GB) demo ISOs: the
    drive session hashes every verifiable ISO by itself in the background,
    which would otherwise read gigabytes in every test that opens a drive."""
    if progress:
        size = os.path.getsize(path)
        progress(size, size)
    return "0" * (128 if algo == "sha512" else 64)


@pytest.fixture(autouse=True)
def no_real_hashing():
    try:
        import gui_qt.bridge.session  # noqa: F401  (Qt may be missing)
        import gui_qt.demo  # noqa: F401
    except ImportError:
        yield
        return
    with patch("gui_qt.bridge.session.compute_checksum", quick_hash), \
            patch("gui_qt.demo.Demo.hash", staticmethod(quick_hash)):
        yield
