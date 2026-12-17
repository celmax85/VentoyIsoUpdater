"""
Download management with progress reporting and checksum verification.
"""

import os
import hashlib
import shutil
import threading
import zipfile
from typing import Callable, Optional

import requests


class DownloadError(Exception):
    pass


_IMAGE_EXTS = (".iso", ".img")


def _unwrap_disk_image_zip(zip_path: str) -> str:
    """
    Some sources (Memtest86+'s open-source build on memtest.org, notably)
    only publish their bootable image zipped up. Ventoy can only boot
    ISO/IMG/WIM/VHD(x)/EFI files, never a raw .zip, so a freshly downloaded
    archive whose sole member is a .iso/.img is transparently unwrapped
    here: the inner image replaces the .zip on disk under a name Ventoy can
    actually boot, instead of a dead file just sitting there.

    Returns the new path, or the original zip path unchanged if it isn't
    this specific single-image-file case (any other error also falls back
    to leaving the .zip as downloaded, rather than raising).
    """
    tmp_extract = None
    try:
        with zipfile.ZipFile(zip_path) as z:
            members = [n for n in z.namelist() if not n.endswith("/")]
            if len(members) != 1:
                return zip_path
            inner_name = members[0]
            ext = os.path.splitext(inner_name)[1].lower()
            if ext not in _IMAGE_EXTS:
                return zip_path

            # Prefer just stripping the trailing ".zip" ("foo.iso.zip" ->
            # "foo.iso"); fall back to appending the inner file's own
            # extension if that doesn't leave a recognized one.
            stripped = os.path.splitext(zip_path)[0]
            new_path = stripped if stripped.lower().endswith(_IMAGE_EXTS) \
                       else stripped + ext
            # Never overwrite an image already sitting on the drive under
            # that name: get a "_1", "_2"... suffixed name instead
            from core.iso_manager import get_download_path
            new_path = get_download_path(os.path.dirname(new_path),
                                         os.path.basename(new_path))

            tmp_extract = new_path + ".part"
            with z.open(inner_name) as src, open(tmp_extract, "wb") as dst:
                shutil.copyfileobj(src, dst)
    except (zipfile.BadZipFile, OSError, ValueError):
        if tmp_extract and os.path.exists(tmp_extract):
            try:
                os.remove(tmp_extract)
            except OSError:
                pass
        return zip_path

    os.replace(tmp_extract, new_path)
    os.remove(zip_path)
    return new_path


def download_file(
    url: str,
    dest_path: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
    checksum: Optional[str] = None,
    checksum_type: str = "sha256",
    chunk_size: int = 1024 * 1024,  # 1 MB
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """
    Downloads a file to dest_path.

    Args:
        url: source URL
        dest_path: destination path (full file path)
        on_progress: callback(bytes_downloaded, total_bytes) called on each chunk
        checksum: expected hash (optional)
        checksum_type: 'sha256' or 'md5'
        chunk_size: chunk size
        cancel_event: threading.Event to cancel the download

    Returns:
        Path of the downloaded file

    Raises:
        DownloadError on failure or cancellation
    """
    tmp_path = dest_path + ".part"

    try:
        with requests.get(url, stream=True, timeout=30) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0

            hasher = hashlib.new(checksum_type) if checksum else None

            with open(tmp_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=chunk_size):
                    if cancel_event and cancel_event.is_set():
                        raise DownloadError("Téléchargement annulé")
                    if chunk:
                        f.write(chunk)
                        if hasher:
                            hasher.update(chunk)
                        downloaded += len(chunk)
                        if on_progress:
                            on_progress(downloaded, total)

        # Checksum verification
        if checksum and hasher:
            computed = hasher.hexdigest()
            if computed.lower() != checksum.lower():
                os.remove(tmp_path)
                raise DownloadError(
                    f"Checksum invalide : attendu {checksum}, obtenu {computed}"
                )

        # Atomic rename (os.replace is atomic on Linux, safe on Windows)
        os.replace(tmp_path, dest_path)

        if dest_path.lower().endswith(".zip"):
            return _unwrap_disk_image_zip(dest_path)
        return dest_path

    except DownloadError:
        raise
    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise DownloadError(f"Erreur téléchargement : {e}") from e


def download_logo(
    url: str,
    dest_path: str,
    size: tuple[int, int] = (128, 128),
) -> tuple[bool, Optional[str]]:
    """
    Downloads (or copies) a logo and converts it to a resized PNG.

    Special ``local:<filename>`` prefix: copies from the project's
    assets/logos/ instead of downloading from the internet.

    Returns (True, None) on success, (False, "reason") on failure.
    """
    try:
        from PIL import Image
        import io

        _MAX_LOGO_BYTES = 5 * 1024 * 1024  # 5 MB

        if url.startswith("local:"):
            # File embedded in the project's assets/logos/
            filename = url[len("local:"):]
            assets_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "logos")
            # Rejects any path traversal attempt (e.g. "local:../../etc/passwd"):
            # filename must name a file directly inside assets_dir, no separator.
            if not filename or "/" in filename or "\\" in filename or filename in (".", ".."):
                return False, "Nom de fichier local invalide"
            src = os.path.join(assets_dir, filename)
            if os.path.realpath(src) != os.path.join(os.path.realpath(assets_dir), filename):
                return False, "Nom de fichier local invalide"
            if not os.path.isfile(src):
                return False, f"Fichier local introuvable : {filename}"
            if os.path.getsize(src) > _MAX_LOGO_BYTES:
                return False, "Logo local trop volumineux (> 5 MB)"
            img = Image.open(src).convert("RGBA")
        else:
            resp = requests.get(url, stream=True, timeout=10)
            resp.raise_for_status()
            # Reads with a size limit to avoid memory exhaustion
            data = b""
            for chunk in resp.iter_content(chunk_size=65536):
                data += chunk
                if len(data) > _MAX_LOGO_BYTES:
                    return False, "Logo trop volumineux (> 5 MB)"
            img = Image.open(io.BytesIO(data)).convert("RGBA")

        img = img.resize(size, Image.LANCZOS)
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        img.save(dest_path, "PNG")
        return True, None

    except requests.HTTPError as e:
        return False, f"HTTP {e.response.status_code if e.response else '?'}"
    except requests.ConnectionError:
        return False, "Connexion impossible"
    except requests.Timeout:
        return False, "Délai d'attente dépassé"
    except Exception as e:
        return False, str(e)[:80]


# ──────────────────────────────────────────────────────────────────────────────
#  Resumable downloads (Qt interface: global queue with pause, resume after
#  a connection cut and rate limit). download_file() above is unchanged.
# ──────────────────────────────────────────────────────────────────────────────

class DownloadCancelled(DownloadError):
    """Stopped on request (pause or cancel): the .part file is kept."""


class DownloadInterrupted(DownloadError):
    """Connection lost: the .part file is kept and the download can resume."""


class NotEnoughSpace(DownloadError):
    def __init__(self, needed: int, free: int):
        super().__init__(f"Espace insuffisant : {needed} octets nécessaires, {free} disponibles")
        self.needed, self.free = needed, free


class RateLimiter:
    """Token bucket shared by downloads; bytes_per_s = 0 means unlimited.
    The rate can be changed while a download runs."""

    def __init__(self, bytes_per_s: int = 0, clock=None, sleep=None):
        import time as _time
        self._clock = clock or _time.monotonic
        self._sleep = sleep or _time.sleep
        self._lock = threading.Lock()
        self._rate = max(0, int(bytes_per_s))
        self._allowance = float(self._rate)
        self._last = self._clock()

    @property
    def rate(self) -> int:
        return self._rate

    def set_rate(self, bytes_per_s: int) -> None:
        with self._lock:
            self._rate = max(0, int(bytes_per_s))
            self._allowance = min(self._allowance, float(self._rate))

    def consume(self, n: int, cancelled: Optional[Callable[[], bool]] = None) -> None:
        """Blocks until `n` bytes may go through (returns early if cancelled)."""
        while True:
            with self._lock:
                now = self._clock()
                rate = self._rate
                if rate <= 0:
                    self._last = now
                    return
                self._allowance = min(float(rate), self._allowance + (now - self._last) * rate)
                self._last = now
                if self._allowance >= min(n, rate):
                    self._allowance -= n
                    return
                wait = (min(n, rate) - self._allowance) / rate
            if cancelled and cancelled():
                return
            self._sleep(min(wait, 0.25))


def partial_path(dest_path: str) -> str:
    return dest_path + ".part"


class ReceivedDigest:
    """SHA-256 of the bytes as they arrive from the network, kept across
    pauses and resumes. `hexdigest()` is None when part of the file was
    received outside of it (a ".part" left by an earlier session)."""

    def __init__(self):
        self._hash, self._size = hashlib.sha256(), 0

    def start(self, offset: int) -> None:
        if offset == 0:
            self._hash, self._size = hashlib.sha256(), 0
        elif self._size != offset:
            self._hash = None

    def update(self, chunk: bytes) -> None:
        if self._hash is not None:
            self._hash.update(chunk)
        self._size += len(chunk)

    def hexdigest(self) -> Optional[str]:
        return self._hash.hexdigest() if self._hash is not None and self._size else None


def download_resumable(
    url: str,
    dest_path: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
    checksum: Optional[str] = None,
    checksum_type: str = "sha256",
    cancel_event: Optional[threading.Event] = None,
    rate_limiter: Optional[RateLimiter] = None,
    check_space: bool = True,
    chunk_size: int = 256 * 1024,
    session=None,
    received: Optional[ReceivedDigest] = None,
) -> str:
    """
    Downloads `url` to `dest_path`, resuming `dest_path + ".part"` with an
    HTTP Range request when it exists (servers that ignore Range restart
    from zero). Returns the final path (a zipped disk image is unwrapped,
    like download_file()).

    Raises DownloadCancelled (cancel_event set: pause or cancel, the .part
    is kept), DownloadInterrupted (network error: the .part is kept),
    NotEnoughSpace, or DownloadError (HTTP error, checksum mismatch: the
    .part is removed when its content is wrong).

    `received`: filled with the digest of what the server sent, to compare
    the copy on the drive with later (no published checksum).
    """
    tmp_path = partial_path(dest_path)
    http = session or requests
    cancelled = (lambda: cancel_event.is_set()) if cancel_event else (lambda: False)
    if cancelled():
        raise DownloadCancelled("Téléchargement annulé")

    offset = os.path.getsize(tmp_path) if os.path.isfile(tmp_path) else 0
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    try:
        resp = http.get(url, stream=True, timeout=(15, 30), headers=headers)
    except requests.RequestException as e:
        raise DownloadInterrupted(f"Connexion impossible : {e}") from e

    with resp:
        if resp.status_code == 416 and offset:
            # Range not satisfiable: the .part is already complete (or junk)
            total = offset
            if received:
                received.start(offset)
        else:
            try:
                resp.raise_for_status()
            except requests.HTTPError as e:
                if resp.status_code >= 500 or resp.status_code == 429:
                    raise DownloadInterrupted(f"HTTP {resp.status_code}") from e
                raise DownloadError(f"HTTP {resp.status_code}") from e
            if offset and resp.status_code != 206:
                offset = 0          # no resume support: start again
            length = int(resp.headers.get("content-length") or 0)
            total = offset + length if length else 0

            if check_space and length:
                folder = os.path.dirname(os.path.abspath(dest_path))
                free = shutil.disk_usage(folder).free
                if free < length:
                    raise NotEnoughSpace(length, free)

            done = offset
            if received:
                received.start(offset)
            if on_progress:
                on_progress(done, total)
            try:
                with open(tmp_path, "ab" if offset else "wb") as f:
                    for chunk in resp.iter_content(chunk_size=chunk_size):
                        if cancelled():
                            raise DownloadCancelled("Téléchargement annulé")
                        if not chunk:
                            continue
                        if rate_limiter:
                            rate_limiter.consume(len(chunk), cancelled)
                        f.write(chunk)
                        if received:
                            received.update(chunk)
                        done += len(chunk)
                        if on_progress:
                            on_progress(done, total)
            except (requests.RequestException, ConnectionError, TimeoutError) as e:
                raise DownloadInterrupted(f"Connexion perdue : {e}") from e
            if total and done < total:
                raise DownloadInterrupted("Connexion perdue : fichier incomplet")

    if checksum:
        from core.iso_manager import compute_checksum, checksum_matches
        try:
            computed = compute_checksum(tmp_path, checksum_type or "sha256",
                                        cancelled=cancelled)
        except ValueError:
            computed = None     # unsupported algorithm: nothing to compare
            checksum = None
        if checksum and computed is None:
            raise DownloadCancelled("Téléchargement annulé")
        if checksum and not checksum_matches(computed, checksum):
            os.remove(tmp_path)
            raise DownloadError(f"Checksum invalide : attendu {checksum}, obtenu {computed}")

    os.replace(tmp_path, dest_path)
    if dest_path.lower().endswith(".zip"):
        return _unwrap_disk_image_zip(dest_path)
    return dest_path
