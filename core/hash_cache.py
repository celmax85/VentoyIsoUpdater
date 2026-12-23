"""
Digests of the files already hashed, so the integrity of a drive's ISOs is
shown again at once the next time it is plugged in (hashing a few GB over
USB takes minutes).

A digest is reused only for the same file: same name, size and
modification time. Stored next to the preferences (hashes.json).

Under RECEIVED is kept the SHA-256 of what the server sent, for downloads
whose publisher gives no hash: the copy on the drive is compared with it.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Optional

import core.preferences as prefs

MAX_ENTRIES = 2000
RECEIVED = "received-sha256"
_lock = threading.Lock()


def _file() -> str:
    return os.path.join(str(prefs._PREFS_DIR), "hashes.json")


def _key(path: str, algo: str) -> Optional[str]:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return "%s:%d:%d:%s" % (algo.lower(), st.st_size, int(st.st_mtime), os.path.basename(path))


def _load() -> dict:
    try:
        with open(_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def lookup(path: str, algo: str) -> Optional[str]:
    key = _key(path, algo)
    if key is None:
        return None
    with _lock:
        value = _load().get(key)
    return value if isinstance(value, str) else None


def renamed(old_name: str, path: str) -> None:
    """The file was renamed to `path` (same size and date): its digests follow."""
    for algo in ("sha256", "sha512", "sha1", "md5", RECEIVED):
        key = _key(path, algo)
        if key is None:
            return
        with _lock:
            digest = _load().get(key[:-len(os.path.basename(path))] + old_name)
        if isinstance(digest, str):
            store(path, algo, digest)


def store(path: str, algo: str, digest: str) -> None:
    key = _key(path, algo)
    if key is None or not digest:
        return
    with _lock:
        data = _load()
        data.pop(key, None)
        data[key] = digest.lower()
        while len(data) > MAX_ENTRIES:
            data.pop(next(iter(data)))
        try:
            os.makedirs(os.path.dirname(_file()), exist_ok=True)
            tmp = _file() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, _file())
        except OSError:
            pass
