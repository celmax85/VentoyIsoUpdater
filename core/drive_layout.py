"""
Which version of the app prepared a drive, and bringing an older drive to
the current way of organizing it, removing the folders it leaves unused.

The app writes ventoy/ventoyisoupdater.json on the drive's data partition
(next to ventoy.json, a folder Ventoy itself ignores apart from its own
files):

    {"app": "VentoyIsoUpdater", "created_with": "2.0.1",
     "app_version": "2.1.0", "layout": 1, "updated_at": "2026-12-09T…"}

`created_with` is the version that created (or first organized) the
drive and never changes; `app_version`/`layout` are the last version that
organized it. When the running app is a different version, "Ma clé" offers
to update the drive: every recognized ISO is moved to the folder the
current layout gives it (core.iso_manager.canonical_dest_folder:
<category>/<distribution>/), Windows Server ISOs still under Microsoft's
cryptic name and Windows 10/11 ones named after their build are renamed, ventoy.json's references to the moved files are
rewritten, and the folders left unused are removed: empty ones, and those
holding nothing but leftovers (abandoned ".part" downloads, archives the
app unzipped, checksum files without their image, Thumbs.db…). A folder
holding anything else is kept; unrecognized files are never touched, and
nothing is ever overwritten. Everything is listed for confirmation first.

On a drive already up to date, a file added by hand since under one of those
names is still offered its readable name, in the folder where it is.
"""

from __future__ import annotations

import datetime
import json
import os
import re
from dataclasses import dataclass
from typing import Optional

from core.iso_manager import canonical_dest_folder
from core.logger import logger

LAYOUT_VERSION = 2           # bump when canonical_dest_folder(), file names or the cleanup change
MARKER_REL = os.path.join("ventoy", "ventoyisoupdater.json")
APP_NAME = "VentoyIsoUpdater"


# ── marker ───────────────────────────────────────────────────────────────────────

def marker_path(mount_point: str) -> str:
    return os.path.join(mount_point, MARKER_REL)


def read_marker(mount_point: str) -> Optional[dict]:
    """The drive's marker, or None (none yet, or unreadable)."""
    try:
        with open(marker_path(mount_point), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write_marker(mount_point: str, app_version: str) -> bool:
    """Records that this version of the app (and its layout) organized the
    drive; `created_with` is kept from an existing marker."""
    old = read_marker(mount_point) or {}
    data = {
        "app": APP_NAME,
        "created_with": old.get("created_with") or app_version,
        "app_version": app_version,
        "layout": LAYOUT_VERSION,
        "updated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    path = marker_path(mount_point)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
        return True
    except OSError as exc:
        logger.warning("Could not write %s: %s", path, exc)
        return False


# ── plan ────────────────────────────────────────────────────────────────────────

@dataclass
class Move:
    src: str          # absolute paths
    dst: str
    distro_id: str
    name: str         # distribution name, for the UI

    @property
    def renamed(self) -> bool:
        return os.path.basename(self.src) != os.path.basename(self.dst)


def canonical_filename(distro_cfg: dict, filename: str) -> str:
    """The name the current layout gives a file: Windows Server ISOs under
    Microsoft's own name get the readable one downloads use, Windows 10/11
    ones named after their build get the release and language; any other
    file keeps its name."""
    variant = str(distro_cfg.get("checker_variant") or "")
    if distro_cfg.get("checker") == "windows" and variant.startswith("server"):
        from sources.windows import WindowsChecker, server_filename, server_variant_of
        if "SERVER_EVAL" in filename.upper() and server_variant_of(filename) == variant:
            lang = re.search(r"x64FRE_([a-z]{2}-[a-z]{2})", filename, re.IGNORECASE)
            build = WindowsChecker(variant).parse_local_version(filename)
            if lang and build:
                return server_filename(variant, build, lang.group(1))
    elif distro_cfg.get("checker") == "windows":
        from sources.windows import client_filename
        return client_filename(filename) or filename
    return filename


def _same(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def plan_layout(mount_point: str, entries: list, distros_db: dict, names_only: bool = False) -> list[Move]:
    """The moves that bring the drive's recognized ISOs to the current
    layout. A move whose destination is already taken (on disk or by an
    earlier move) is left out: nothing is ever overwritten. `names_only`:
    files are renamed where they are, none changes folder."""
    by_id = {d["id"]: d for d in distros_db.get("distros", []) if "id" in d}
    moves: list[Move] = []
    taken: set = set()
    for e in entries:
        cfg = by_id.get(e.distro_id or "")
        if cfg is None:
            continue
        folder = os.path.dirname(e.path) if names_only else canonical_dest_folder(mount_point, cfg)
        dst = os.path.join(folder, canonical_filename(cfg, e.filename))
        if _same(dst, e.path):
            continue
        key = os.path.normcase(os.path.normpath(dst))
        if key in taken or os.path.exists(dst):
            continue
        taken.add(key)
        moves.append(Move(e.path, dst, cfg["id"], cfg.get("name", cfg["id"])))
    return moves


# ── unused folders ──────────────────────────────────────────────────────────────

# never looked into: Ventoy's own folder, the systems' ones
_PROTECTED = {"ventoy", "system volume information", "$recycle.bin", "recycler", "efi",
              "boot", "lost+found"}
_JUNK = {"thumbs.db", "desktop.ini", ".ds_store", ".directory", "ehthumbs.db"}
# files next to an image: moved with it, leftovers without it
SIDECARS = (".sha256", ".sha256sum", ".sha512", ".md5", ".sig", ".asc", "-CHECKSUM", ".torrent")

_IMAGE_EXTS = (".iso", ".img", ".wim", ".vhd", ".vhdx", ".efi", ".vtoy")


@dataclass
class Cleanup:
    folder: str           # absolute path of the folder removed
    files: list           # absolute paths of the leftovers deleted with it
    size: int = 0
    emptied: bool = False # holds images the moves take away


def _patterns(distros_db: dict) -> list:
    return [re.compile(p, re.IGNORECASE) for d in distros_db.get("distros", [])
            for p in d.get("filename_patterns", [])]


def is_leftover(name: str, patterns: list) -> bool:
    """A file that is of no use on its own: junk the OSes leave, a download
    the app never finished (".part"), an archive of a known image (the app
    unzips Memtest86+'s, older versions kept the zip, "…iso_1.zip" duplicates
    included), a checksum or signature file of an image. The same extensions
    on anything else (a PGP key in .asc, a film's .torrent, video.mkv.part)
    are the user's own files."""
    low = name.lower()
    if low in _JUNK or name.startswith("._"):
        return True
    for ext in (".part", *SIDECARS):
        if low.endswith(ext.lower()):
            base = name[:-len(ext)]
            return base.lower().endswith(_IMAGE_EXTS) or any(p.search(base) for p in patterns)
    if low.endswith(".zip"):
        base = re.sub(r"_\d+(\.zip)$", r"\1", name, flags=re.IGNORECASE)
        return any(p.search(base) for p in patterns)
    return False


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def plan_cleanup(mount_point: str, distros_db: dict, moves: list = (), keep=()) -> list[Cleanup]:
    """The folders that are unused once `moves` are done: every file in
    them (subfolders included) is a leftover or moves away, and no move
    lands in them. Only the topmost such folders are listed. `keep`: paths
    never deleted (".part" files of downloads still queued or paused)."""
    root = os.path.normpath(mount_point)
    patterns = _patterns(distros_db)
    gone = {_key(m.src) for m in moves}
    for m in moves:                      # sidecar files go with their image
        gone |= {_key(m.src + ext) for ext in SIDECARS}
    landing = {_key(os.path.dirname(m.dst)) for m in moves}
    keep = {_key(k) for k in keep}
    unused: dict = {}                    # folder key -> (files, size, emptied)

    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        if os.path.normpath(dirpath) == root:
            break
        rel_top = os.path.relpath(dirpath, root).split(os.sep)[0]
        if rel_top.lower() in _PROTECTED or rel_top.startswith((".", "$")):
            continue
        k = _key(dirpath)
        if k in landing or any(l.startswith(k + os.sep) for l in landing) or os.path.islink(dirpath):
            continue
        if not all(_key(os.path.join(dirpath, d)) in unused for d in dirnames):
            continue
        files, size, ok, emptied = [], 0, True, False
        for f in filenames:
            path = os.path.join(dirpath, f)
            pk = _key(path)
            if pk in gone:
                emptied = True
                continue
            if pk in keep or os.path.islink(path) or not is_leftover(f, patterns):
                ok = False
                break
            files.append(path)
            try:
                size += os.path.getsize(path)
            except OSError:
                pass
        if not ok:
            continue
        for d in dirnames:
            sub_files, sub_size, sub_emptied = unused[_key(os.path.join(dirpath, d))]
            files += sub_files
            size += sub_size
            emptied = emptied or sub_emptied
        unused[k] = (files, size, emptied)

    out = []
    for dirpath, dirnames, _f in os.walk(root):
        k = _key(dirpath)
        if k in unused and k != _key(root):
            out.append(Cleanup(dirpath, *unused[k]))
            dirnames[:] = []             # its subfolders go with it
    return sorted(out, key=lambda c: c.folder.lower())


def needs_update(marker: Optional[dict], app_version: str) -> bool:
    """True when the drive was organized by another version of the app (or
    with an older layout), or never by this app."""
    if not marker:
        return True
    return marker.get("app_version") != app_version or marker.get("layout") != LAYOUT_VERSION


# ── applying ────────────────────────────────────────────────────────────────────

def ventoy_path(mount_point: str, path: str) -> str:
    """"/linux/Ubuntu/x.iso": how ventoy.json names a file of the drive."""
    rel = os.path.relpath(path, mount_point).replace("\\", "/")
    return "/" + ("" if rel == "." else rel)


def _rewrite(value, renames: dict):
    if isinstance(value, str):
        return renames.get(value, value)
    if isinstance(value, list):
        return [_rewrite(v, renames) for v in value]
    if isinstance(value, dict):
        return {k: _rewrite(v, renames) for k, v in value.items()}
    return value


def _remove_empty_dirs(mount_point: str, folders) -> None:
    """Removes the given folders and their parents up to the drive's root,
    as long as they are empty (os.rmdir: never anything in them)."""
    root = os.path.normpath(mount_point)
    for folder in sorted(set(folders), key=len, reverse=True):
        d = os.path.normpath(folder)
        while d != root and d.startswith(root + os.sep):
            try:
                if os.listdir(d):
                    break
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)


def _remove_tree_if_empty(folder: str) -> None:
    for dirpath, _d, _f in os.walk(folder, topdown=False):
        try:
            os.rmdir(dirpath)
        except OSError:
            pass


def apply_cleanup(mount_point: str, cleanups: list[Cleanup], keep=()) -> int:
    """Deletes the leftovers listed, then the folders if nothing else
    appeared in them meanwhile (os.rmdir only, never a whole tree).
    Returns the number of folders removed."""
    keep = {_key(k) for k in keep}
    root = _key(mount_point)
    removed = 0
    for c in cleanups:
        if not _key(c.folder).startswith(root + os.sep):
            continue
        for f in c.files:
            if _key(f) in keep or not _key(f).startswith(_key(c.folder) + os.sep):
                continue
            try:
                os.remove(f)
                logger.info("Drive layout: removed leftover %s", f)
            except OSError as exc:
                logger.warning("Drive layout: %s not removed: %s", f, exc)
        _remove_tree_if_empty(c.folder)
        if not os.path.exists(c.folder):
            removed += 1
    return removed


def _move_sidecars(m: Move) -> None:
    for ext in SIDECARS:
        if os.path.isfile(m.src + ext) and not os.path.exists(m.dst + ext):
            try:
                os.rename(m.src + ext, m.dst + ext)
            except OSError:
                pass


def tidy_ventoy_json(mount_point: str, ventoy_json_path: Optional[str], renames: dict = None) -> None:
    """Rewrites ventoy.json's references to moved files and drops the
    "parent" icon rules of folders that no longer exist (the rules of the
    new folders are written by apply_menu_classes)."""
    if not ventoy_json_path or not os.path.isfile(ventoy_json_path):
        return
    from core.theme_manager import load_ventoy_json, save_ventoy_json
    data = load_ventoy_json(ventoy_json_path)
    new = _rewrite(data, renames or {})
    if isinstance(new.get("menu_class"), list):
        new["menu_class"] = [r for r in new["menu_class"] if not (
            isinstance(r, dict) and r.get("parent")
            and not os.path.isdir(os.path.join(mount_point, str(r["parent"]).lstrip("/"))))]
    if new != data:
        save_ventoy_json(ventoy_json_path, new)


def apply_layout(mount_point: str, moves: list[Move], ventoy_json_path: Optional[str] = None,
                 progress=None) -> tuple[list[Move], list[tuple[Move, str]]]:
    """Moves the files (renames on the same partition: instant) with their
    checksum/signature files, rewrites ventoy.json's references to them
    (per-image plugins: persistence, auto_install, menu_alias…), removes
    the folders left empty. Returns (done, [(move, error)])."""
    done, failed = [], []
    for i, m in enumerate(moves):
        try:
            if os.path.exists(m.dst):
                raise FileExistsError(m.dst)
            os.makedirs(os.path.dirname(m.dst), exist_ok=True)
            os.rename(m.src, m.dst)
            _move_sidecars(m)
            done.append(m)
            logger.info("Drive layout: %s -> %s", m.src, m.dst)
        except OSError as exc:
            failed.append((m, str(exc)))
            logger.warning("Drive layout: %s not moved: %s", m.src, exc)
        if progress:
            progress(i + 1, len(moves))

    _remove_empty_dirs(mount_point, [os.path.dirname(m.src) for m in done])
    if done:
        tidy_ventoy_json(mount_point, ventoy_json_path,
                         {ventoy_path(mount_point, m.src): ventoy_path(mount_point, m.dst) for m in done})
    return done, failed
