"""
Drive profiles: a named list of ISOs to keep on a Ventoy drive.

A profile is stored next to the preferences (profiles.json in the same
folder as prefs.json) and can be exported to / imported from a
`.ventoyprofile` file (JSON). Comparing a profile with the ISOs found on a
drive tells which ones are conform, outdated or missing.

Rules per ISO:
  - "latest": the newest version published by the source;
  - "lts":    the newest long-term-support version. Until checkers expose
              which releases are LTS, it is compared like "latest";
  - "pinned": exactly `version`.
"""

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from typing import Iterable, Optional

import core.preferences as prefs

RULES = ("latest", "lts", "pinned")
FILE_FORMAT = "ventoyprofile"
FILE_VERSION = 1
PROFILE_EXTENSION = ".ventoyprofile"


@dataclass
class ProfileItem:
    distro_id: str
    rule: str = "latest"
    version: Optional[str] = None   # only for rule == "pinned"

    def __post_init__(self):
        if not isinstance(self.distro_id, str) or not self.distro_id:
            raise ValueError("ProfileItem.distro_id must be a non-empty string")
        if self.rule not in RULES:
            raise ValueError(f"Unknown rule: {self.rule!r}")
        if self.rule == "pinned" and not self.version:
            raise ValueError("A pinned ISO needs a version")


@dataclass
class Profile:
    name: str
    items: list = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("A profile needs a name")
        self.name = self.name.strip()
        self.items = [i if isinstance(i, ProfileItem) else ProfileItem(**i) for i in self.items]

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "items": [asdict(i) for i in self.items]}

    @classmethod
    def from_dict(cls, data: dict) -> "Profile":
        if not isinstance(data, dict):
            raise ValueError("Invalid profile")
        items = data.get("items") or []
        if not isinstance(items, list):
            raise ValueError("Invalid profile items")
        clean = [
            {k: v for k, v in i.items() if k in ("distro_id", "rule", "version")}
            for i in items if isinstance(i, dict)
        ]
        kwargs = {"name": data.get("name"), "items": clean}
        if isinstance(data.get("id"), str) and data["id"]:
            kwargs["id"] = data["id"]
        return cls(**kwargs)


# --- storage ----------------------------------------------------------------

def profiles_path() -> str:
    return str(prefs._PREFS_DIR / "profiles.json")


def load_profiles(path: Optional[str] = None) -> list[Profile]:
    """Every saved profile; invalid entries are skipped, a missing or
    corrupt file gives an empty list."""
    path = path or profiles_path()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return []
    out = []
    for entry in (data.get("profiles") if isinstance(data, dict) else None) or []:
        try:
            out.append(Profile.from_dict(entry))
        except (TypeError, ValueError):
            continue
    return out


def save_profiles(profiles: Iterable[Profile], path: Optional[str] = None) -> None:
    path = path or profiles_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": FILE_VERSION, "profiles": [p.to_dict() for p in profiles]},
                  f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def export_profile(profile: Profile, path: str) -> None:
    data = {"format": FILE_FORMAT, "version": FILE_VERSION, **profile.to_dict()}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def import_profile(path: str) -> Profile:
    """Reads a .ventoyprofile file. The imported profile gets a new id so
    importing twice never overwrites an existing profile."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != FILE_FORMAT:
        raise ValueError("Not a .ventoyprofile file")
    profile = Profile.from_dict(data)
    profile.id = uuid.uuid4().hex
    return profile


# --- comparison with a drive --------------------------------------------------

@dataclass
class DriveIso:
    """What the comparison needs to know about one ISO on the drive."""
    distro_id: Optional[str]
    local_version: Optional[str] = None
    outdated: bool = False          # result of the version check
    filename: Optional[str] = None  # helps pinned versions the checker can't parse


def _has_version(iso: "DriveIso", version: str) -> bool:
    """The ISO is this version: parsed version, else the version written in
    its file name ("Win11_25H2_French_x64.iso" is 25H2)."""
    import re
    if iso.local_version:
        return iso.local_version == version
    if not iso.filename or not version:
        return False
    return re.search(r"(?<![0-9A-Za-z])%s(?![0-9A-Za-z])" % re.escape(version), iso.filename, re.I) is not None


@dataclass
class ProfileComparison:
    conform: list = field(default_factory=list)
    outdated: list = field(default_factory=list)
    missing: list = field(default_factory=list)

    @property
    def state(self) -> str:
        """"ok" (everything conform), "warn" (something to do) or
        "absent" (none of the profile's ISOs is on the drive)."""
        if not self.conform and not self.outdated:
            return "absent" if self.missing else "ok"
        if self.outdated or self.missing:
            return "warn"
        return "ok"


def compare(profile: Profile, drive_isos: Iterable[DriveIso]) -> ProfileComparison:
    by_distro: dict[str, list[DriveIso]] = {}
    for iso in drive_isos:
        if iso.distro_id:
            by_distro.setdefault(iso.distro_id, []).append(iso)

    result = ProfileComparison()
    for item in profile.items:
        present = by_distro.get(item.distro_id, [])
        if not present:
            result.missing.append(item)
        elif item.rule == "pinned":
            if any(_has_version(i, item.version) for i in present):
                result.conform.append(item)
            else:
                result.outdated.append(item)
        elif any(not i.outdated for i in present):
            result.conform.append(item)
        else:
            result.outdated.append(item)
    return result


# --- versions and LTS ------------------------------------------------------------------

def version_key(version: Optional[str]) -> tuple:
    """Natural sort key: "24.04.3" < "26.04.1", "1.7.0-8" < "1.7.0-10"."""
    import re
    parts = re.findall(r"\d+|[a-zA-Z]+", version or "")
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in parts)


# Ubuntu and the systems built on its LTS cycle: "YY.04" with an even YY.
_LTS_EVEN_APRIL = ("ubuntu_", "kubuntu", "xubuntu", "lubuntu", "popos_")
# Systems where every stable release is long-term supported (LTS = latest).
_LTS_ALL = ("debian", "linuxmint_", "elementary", "zorin_", "linux_lite", "rocky", "almalinux", "kde_neon")


def supports_lts(distro_id: str) -> bool:
    return distro_id.startswith(_LTS_EVEN_APRIL) or distro_id.startswith(_LTS_ALL)


def is_lts(distro_id: str, version: Optional[str]) -> bool:
    import re
    if not version:
        return False
    if distro_id.startswith(_LTS_EVEN_APRIL):
        m = re.match(r"(\d{2})\.04(\b|\.)", version)
        return bool(m) and int(m.group(1)) % 2 == 0
    return distro_id.startswith(_LTS_ALL)


def newest_lts(distro_id: str, versions: Iterable[str]) -> Optional[str]:
    lts = [v for v in versions if is_lts(distro_id, v)]
    return max(lts, key=version_key) if lts else None


def target_version(item: ProfileItem, latest: Optional[str] = None,
                   lts: Optional[str] = None) -> Optional[str]:
    """The version this item asks for, when known."""
    if item.rule == "pinned":
        return item.version
    if item.rule == "lts":
        return lts or (latest if supports_lts(item.distro_id) and is_lts(item.distro_id, latest) else None)
    return latest


@dataclass
class ItemStatus:
    item: ProfileItem
    status: str                       # "conform" | "outdated" | "missing"
    local_version: Optional[str] = None
    target: Optional[str] = None


def item_statuses(profile: Profile, drive_isos: Iterable[DriveIso],
                  latest: Optional[dict] = None, lts: Optional[dict] = None) -> list[ItemStatus]:
    """One line per profile item, in the profile's order. `latest` / `lts`
    map distro id -> version when known; without them the drive's own
    check result decides (as compare() does)."""
    latest, lts = latest or {}, lts or {}
    by_distro: dict[str, list[DriveIso]] = {}
    for iso in drive_isos:
        if iso.distro_id:
            by_distro.setdefault(iso.distro_id, []).append(iso)
    out = []
    for item in profile.items:
        present = by_distro.get(item.distro_id, [])
        target = target_version(item, latest.get(item.distro_id), lts.get(item.distro_id))
        best = max((i.local_version for i in present if i.local_version), key=version_key, default=None)
        if not present:
            out.append(ItemStatus(item, "missing", None, target))
            continue
        if item.rule == "pinned":
            ok = any(_has_version(i, item.version) for i in present)
            out.append(ItemStatus(item, "conform" if ok else "outdated",
                                  item.version if ok else best, target))
            continue
        if item.rule == "lts" and target:
            ok = any(i.local_version and version_key(i.local_version) >= version_key(target) for i in present)
            out.append(ItemStatus(item, "conform" if ok else "outdated", best, target))
            continue
        ok = any(not i.outdated for i in present)
        out.append(ItemStatus(item, "conform" if ok else "outdated", best, target))
    return out


def comparison_from_statuses(statuses: Iterable[ItemStatus]) -> ProfileComparison:
    res = ProfileComparison()
    for s in statuses:
        getattr(res, s.status).append(s.item)
    return res
