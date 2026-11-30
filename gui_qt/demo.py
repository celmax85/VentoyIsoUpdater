"""
`--demo`: the sample situation of the mockups, built from real objects.

Three drives are created as folders in a temporary directory, with empty
(sparse) ISO files named like the real ones, so the real scanner and the
real distros.json matching run on them. Only what needs a USB stick or
the network is simulated: the hardware identity of the drives and the
version check (fixed "latest" versions). Profiles are written to a
temporary profiles.json and read back through core.profiles; a download
is put in the real queue model. Nothing outside the temporary directory
is touched.
"""

import atexit
import io
import json
import os
import shutil
import tempfile
import time

from core.profiles import Profile, ProfileItem, save_profiles
from core.ventoy_scanner import DriveHardware, VentoyDrive
from core.version_checker import CheckResult, UpdateStatus
from gui_qt.bridge.drives import DetectedDrive, drive_from_folder
from sources.base import VersionInfo

GB = 1024 ** 3

# (folder, file, size in GB, days since added)
DEMO_DRIVES = [
    {
        "key": "sandisk",
        "vendor": "SanDisk", "disk_size": 64_000_000_000, "total": 57.7 * GB,
        "ventoy": "1.1.07", "theme": True,
        "isos": [
            ("ubuntu", "ubuntu-24.04.3-desktop-amd64.iso", 6.2, 262),
            ("fedora", "Fedora-Workstation-Live-x86_64-44-1.7.iso", 2.3, 211),
            ("manjaro", "manjaro-kde-25.0.10-251013-x86_64.iso", 3.9, 101),
            ("debian", "debian-13.2.0-amd64-netinst.iso", 0.75, 20),
            ("proxmox", "proxmox-ve_9.1-1.iso", 1.6, 7),
            ("kali", "kali-linux-2026.3-installer-amd64.iso", 4.1, 59),
            ("outils", "HBCD_PE_x64.iso", 3.1, 262),
            ("windows", "Win11_25H2_French_x64.iso", 7.4, 45),
        ],
    },
    {
        "key": "atelier",
        "vendor": "Kingston", "disk_size": 32_000_000_000, "total": 28.8 * GB,
        "ventoy": "1.1.05", "name": "Clé atelier seniors",
        "isos": [
            ("linux", "linuxmint-22.2-cinnamon-64bit.iso", 2.9, 90),
            ("linux", "ubuntu-24.04.3-desktop-amd64.iso", 6.2, 90),
        ],
    },
    {
        "key": "bts",
        "vendor": "Samsung", "disk_size": 128_000_000_000, "total": 115.2 * GB,
        "ventoy": "1.1.07", "name": "Clé BTS SIO",
        "isos": [
            ("server", "debian-13.2.0-amd64-netinst.iso", 0.75, 30),
            ("server", "proxmox-ve_9.1-1.iso", 1.6, 30),
        ],
    },
]

# distro id -> (latest version, size hint, checksum type)
LATEST = {
    "ubuntu_desktop": ("26.04.1", "6.3 GB", "sha256"),
    "fedora_workstation": ("45", "2.4 GB", "sha256"),
    "manjaro_kde": ("26.0.1", "4.0 GB", "sha256"),
    "debian": ("13.2.0", "0.8 GB", "sha512"),
    "proxmox": ("9.1-1", "1.6 GB", "sha256"),
    "kali": ("2026.3", "4.1 GB", "sha256"),
    "linuxmint_cinnamon": ("22.2", "2.9 GB", "sha256"),
}
# systems that can be added from "Ajouter des ISO": (version, file, size)
DEMO_NEW = {
    "systemrescue": ("12.01", "systemrescue-12.01-amd64.iso", "1.1 GB"),
    "clonezilla": ("3.2.2-15", "clonezilla-live-3.2.2-15-amd64.iso", "0.48 GB"),
    "gparted": ("1.7.0-8", "gparted-live-1.7.0-8-amd64.iso", "0.56 GB"),
    "memtest86plus": ("7.20", "memtest86+-7.20.iso", "0.03 GB"),
    "linuxmint_cinnamon": ("22.2", "linuxmint-22.2-cinnamon-64bit.iso", "2.9 GB"),
    "zorin_core": ("18", "Zorin-OS-18-Core-64-bit.iso", "3.4 GB"),
    "popos_intel": ("24.04", "pop-os_24.04_amd64_intel_21.iso", "2.6 GB"),
    "almalinux": ("10.1", "AlmaLinux-10.1-x86_64-dvd.iso", "11.4 GB"),
    "tails": ("7.3", "tails-amd64-7.3.iso", "1.5 GB"),
    "parrot_security": ("7.1", "Parrot-security-7.1_amd64.iso", "5.4 GB"),
    "nobara": ("43", "Nobara-43-Official-2026-10-02.iso", "4.3 GB"),
}
for _id, (_v, _f, _s) in DEMO_NEW.items():
    LATEST.setdefault(_id, (_v, _s, "sha256"))
MANUAL = {"hirens", "windows11"}
# older releases shown by the version browser (newest first, after the latest)
DEMO_HISTORY = {
    "ubuntu_desktop": ["25.10", "24.04.3", "22.04.5"],
    "linuxmint_cinnamon": ["22.1", "21.3"],
    "zorin_core": ["17.3", "16.3"],
    "fedora_workstation": ["44", "43"],
    "debian": ["12.12.0", "11.11.0"],
    "popos_intel": ["22.04"],
    "gparted": ["1.7.0-1", "1.6.0-10"],
    "clonezilla": ["3.2.1-28", "3.2.0-5"],
    "systemrescue": ["12.00", "11.03"],
    "memtest86plus": ["7.10", "7.00"],
}
DEMO_SIZES: dict = {}   # file name of a newer version -> size in GB (fake downloads)

# items: distro id, or (distro id, rule, version)
DEMO_PROFILES = [
    ("Clé dépannage", ["hirens", ("windows11", "pinned", "25H2"), ("ubuntu_desktop", "lts", None),
                       "gparted", "clonezilla"]),
    ("Découverte Linux", ["ubuntu_desktop", "fedora_workstation", "debian"]),
    ("Serveurs", ["truenas_scale", "rocky"]),
]


class Demo:
    FETCH_STEP = 9 * 1024 ** 2   # bytes per 0.2 s tick of the fake download (~45 MB/s)

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="ventoyisoupdater-demo-")
        atexit.register(shutil.rmtree, self.root, True)
        self.drives: list[DetectedDrive] = []
        for spec in DEMO_DRIVES:
            self.drives.append(self._make_drive(spec))
        self.names = {d.id: spec["name"] for d, spec in zip(self.drives, DEMO_DRIVES) if spec.get("name")}
        self.profiles_path = os.path.join(self.root, "profiles.json")
        save_profiles(
            [Profile(name, [ProfileItem(*i) if isinstance(i, tuple) else ProfileItem(i) for i in ids])
             for name, ids in DEMO_PROFILES],
            self.profiles_path,
        )

    def _make_drive(self, spec) -> DetectedDrive:
        mount = os.path.join(self.root, spec["key"])
        os.makedirs(os.path.join(mount, "ventoy"), exist_ok=True)
        used = 0
        now = time.time()
        for folder, filename, size_gb, age_days in spec["isos"]:
            path = os.path.join(mount, folder, filename)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            size = int(size_gb * GB)
            with open(path, "wb") as f:
                f.truncate(size)            # sparse: takes no real disk space
            stamp = now - age_days * 86400
            os.utime(path, (stamp, stamp))
            used += size
        if spec.get("theme"):
            make_demo_theme(mount, [folder for folder, *_ in spec["isos"]])
        drive: VentoyDrive = drive_from_folder(mount)
        drive.ventoy_version = spec["ventoy"]
        hw = DriveHardware(volume_id="demo-" + spec["key"], vendor=spec["vendor"],
                           disk_size=spec["disk_size"], removable=True)
        total = int(spec["total"])
        return DetectedDrive(drive=drive, hardware=hw, total=total, free=max(0, total - used))

    # -- injected into the real objects ----------------------------------------------
    def detect(self) -> list[DetectedDrive]:
        return list(self.drives)

    @staticmethod
    def check(isos, on_result):
        """Offline stand-in for core.version_checker.check_all."""
        results = []
        for iso in isos:
            time.sleep(0.05)   # lets the "Vérification…" state be seen
            if iso.distro_id in MANUAL:
                res = CheckResult(iso=iso, status=UpdateStatus.MANUAL)
            elif iso.distro_id in LATEST:
                version, size, ctype = LATEST[iso.distro_id]
                local = iso.local_version or ""
                new_name = iso.filename.replace(local, version) if local and local in iso.filename \
                    else iso.filename
                DEMO_SIZES[new_name] = float(size.split()[0])
                info = VersionInfo(version=version, download_url="https://example.invalid/",
                                   filename=new_name, checksum="0" * (128 if ctype == "sha512" else 64),
                                   checksum_type=ctype, size_hint=size)
                outdated = (iso.local_version or "") != version
                res = CheckResult(iso=iso, status=UpdateStatus.OUTDATED if outdated else UpdateStatus.UP_TO_DATE,
                                  latest_info=info)
            else:
                res = CheckResult(iso=iso, status=UpdateStatus.UNKNOWN)
            results.append(res)
            on_result(res)
        return results

    @staticmethod
    def hash(path, algo="sha256", progress=None, cancelled=None):
        """Stand-in for core.iso_manager.compute_checksum: the demo files
        are empty, so it reports the checksum the demo "published"."""
        total = os.path.getsize(path)
        for step in range(1, 21):
            if cancelled and cancelled():
                return None
            time.sleep(0.04)
            if progress:
                progress(total * step // 20, total)
        return "0" * (128 if algo == "sha512" else 64)

    # --- "Créer une clé" wizard: nothing ever touches a real disk ------------------
    @staticmethod
    def usb_scan():
        time.sleep(0.2)
        return [
            {"device": "/dev/sdx", "nominalGb": 64, "name": "SanDisk Ultra", "sizeBytes": 64e9, "files": 3,
             "usedBytes": 12.4 * GB, "big": False, "mountPoint": "/media/demo/SANDISK"},
            {"device": "/dev/sdy", "nominalGb": 32, "name": "Kingston DataTraveler", "sizeBytes": 32e9, "files": 0,
             "usedBytes": 0.0, "big": False, "mountPoint": "/media/demo/KINGSTON"},
            {"device": "/dev/sdz", "nominalGb": 1000, "name": "Samsung T7", "sizeBytes": 1e12, "files": 52,
             "usedBytes": 418e9, "big": True, "mountPoint": "/media/demo/T7"},
        ]

    @staticmethod
    def ventoy_prepare(ctx):
        for i in range(5):
            ctx.progress(i / 5)
            time.sleep(0.1)
        return {"script": "/demo/ventoy-1.1.18/Ventoy2Disk.sh", "version": "1.1.18",
                "latest": True, "offline": False}

    def ventoy_install(self, device, script, options, on_line):
        for line, pause in [("umount %s … ok" % device, 0.4),
                            ("Create partitions on %s by parted in MBR style ..." % device, 0.8),
                            ("Format partition 1 %s1 ..." % device, 0.6),
                            ("writing data to disk ...", 1.2), ("sync data ...", 0.5),
                            ("esp partition processing ...", 0.4),
                            ("Install Ventoy to %s successfully finished." % device, 0.1)]:
            on_line(line)
            time.sleep(pause)
        if not os.path.isdir(self.root):
            return False, "demo closed"    # the app quit meanwhile: create nothing
        # the freshly made drive shows up, empty
        spec = {"key": "new-%d" % len(self.drives), "vendor": "SanDisk", "disk_size": 64_000_000_000,
                "total": 57.7 * GB, "ventoy": "1.1.18", "isos": []}
        self.drives.append(self._make_drive(spec))
        return True, ""

    @staticmethod
    def latest(cfg):
        """Stand-in for core.version_checker.fetch_latest."""
        time.sleep(0.3)
        item = DEMO_NEW.get(cfg["id"])
        if item is None and cfg["id"] in LATEST and cfg["id"] not in MANUAL:
            version, size, _ctype = LATEST[cfg["id"]]
            item = (version, "%s-%s.iso" % (cfg["id"].replace("_", "-"), version), size)
        if item is None:
            return None
        version, filename, size = item
        DEMO_SIZES[filename] = float(size.split()[0])
        return VersionInfo(version=version, download_url="https://example.invalid/" + filename,
                           filename=filename, checksum="0" * 64, checksum_type="sha256",
                           size_hint=size)

    @staticmethod
    def all_versions(cfg):
        """Stand-in for core.version_checker.fetch_all_versions."""
        time.sleep(0.4)
        latest = LATEST.get(cfg["id"])
        if latest is None:
            return []
        version, size, _ctype = latest
        out = []
        history = DEMO_HISTORY.get(cfg["id"], ["previous", "older"])
        for i, v in enumerate([version, version + "-rc1"] + history):
            name = "%s-%s.iso" % (cfg["id"].replace("_", "-"), v)
            if i == 0 and cfg["id"] in DEMO_NEW:
                name = DEMO_NEW[cfg["id"]][1]
            DEMO_SIZES[name] = float(size.split()[0])
            out.append(VersionInfo(version=v, download_url="https://example.invalid/" + name,
                                   filename=name, size_hint=size, stable=not v.endswith("rc1")))
        return out

    @staticmethod
    def fetch(url, dest_path, on_progress=None, checksum=None, checksum_type="sha256",
              cancel_event=None, rate_limiter=None, **_kw):
        """Stand-in for core.downloader.download_resumable: "downloads" a
        sparse file at about 45 MB/s, with the same .part / resume / pause
        behaviour."""
        from core.downloader import DownloadCancelled, partial_path
        name = os.path.basename(dest_path)
        total = int(DEMO_SIZES.get(name, 2.5) * GB)
        part = partial_path(dest_path)
        done = os.path.getsize(part) if os.path.exists(part) else 0
        step = Demo.FETCH_STEP
        while done < total:
            if cancel_event is not None and cancel_event.is_set():
                raise DownloadCancelled("Téléchargement annulé")
            chunk = min(step, total - done)
            if rate_limiter is not None:
                rate_limiter.consume(chunk, cancel_event.is_set if cancel_event else None)
            time.sleep(0.2)
            done += chunk
            with open(part, "ab") as f:
                f.truncate(done)
            if on_progress:
                on_progress(done, total)
        os.replace(part, dest_path)
        return dest_path


# --- a GRUB theme for the demo drive (Personnaliser → Menu de démarrage) ----------
DEMO_THEME = """# Demo theme (VentoyIsoUpdater --demo)
desktop-image: "background.png"
desktop-color: "#0c1628"
title-text: "Ventoy 1.1.07"
title-font: "Inter Bold 32"
title-color: "#e8eef8"
terminal-box: "terminal_box_*.png"

+ boot_menu {
  left = 24%
  top = 18%
  width = 52%
  height = 60%
  menu_pixmap_style = "menu_*.png"
  item_font = "Inter Regular 16"
  item_color = "#c7d2e0"
  selected_item_color = "#ffffff"
  item_height = 40
  item_spacing = 6
  item_padding = 18
  icon_width = 32
  icon_height = 32
  item_icon_space = 12
  selected_item_pixmap_style = "select_*.png"
  scrollbar = true
  scrollbar_width = 6
  scrollbar_frame = "slider_*.png"
  scrollbar_thumb = "thumb_*.png"
}

+ progress_bar {
  id = "__timeout__"
  left = 30%
  top = 81%
  width = 40%
  height = 20
  text = "@TIMEOUT_NOTIFICATION_SHORT@"
  text_color = "#b5c2d6"
  font = "Inter Regular 14"
  bar_style = "progress_bar_*.png"
  highlight_style = "progress_highlight_*.png"
}

+ label {
  top = 90%
  left = 20%
  width = 60%
  align = "center"
  color = "#b5c2d6"
  font = "Inter Regular 14"
  text = "@VTOY_HOTKEY_TIP@"
}
"""
# folder -> GRUB class (icon); "manjaro" has no icon on purpose (shows "1 manquant")
DEMO_CLASSES = {"ubuntu": "ubuntu", "fedora": "fedora", "manjaro": "manjaro", "debian": "debian",
                "proxmox": "proxmox", "kali": "kali", "outils": "hirens", "windows": "windows"}


def _rounded(w, h, radius, fill, outline=None):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=fill, outline=outline)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def make_demo_theme(mount: str, folders) -> None:
    from PIL import Image, ImageDraw, ImageFilter
    from core import grub_theme as gt
    theme = os.path.join(mount, "ventoy", "theme")
    os.makedirs(os.path.join(theme, "icons"), exist_ok=True)
    with open(os.path.join(theme, "theme.txt"), "w", encoding="utf-8") as f:
        f.write(DEMO_THEME)
    # background: dark blue gradient with two soft lights
    bg = Image.new("RGB", (480, 270))
    d = ImageDraw.Draw(bg)
    for y in range(270):
        t = y / 269
        d.line([(0, y), (480, y)], fill=(int(12 + 10 * t), int(22 + 22 * t), int(40 + 36 * t)))
    glow = Image.new("RGB", (480, 270), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-60, 150, 200, 380), fill=(20, 120, 110))
    gd.ellipse((330, -90, 560, 120), fill=(40, 60, 130))
    bg = Image.blend(bg, glow.filter(ImageFilter.GaussianBlur(60)), 0.35)
    bg.resize((1920, 1080), Image.BICUBIC).save(os.path.join(theme, "background.png"))
    files = {}
    files.update(gt.slice_nine(_rounded(96, 96, 18, (255, 255, 255, 20), (255, 255, 255, 46)), "menu", 22))
    files.update({k: v for k, v in gt.slice_nine(_rounded(96, 40, 10, (45, 212, 191, 64)), "select", 12).items()
                  if k in ("select_w.png", "select_c.png", "select_e.png")})
    files.update(gt.slice_nine(_rounded(48, 48, 6, (8, 12, 20, 230), (255, 255, 255, 60)), "terminal_box", 12))
    files.update(gt.slice_nine(_rounded(40, 8, 4, (255, 255, 255, 26)), "progress_bar", 3))
    files.update(gt.slice_nine(_rounded(40, 8, 4, (45, 212, 191, 255)), "progress_highlight", 3))
    for name, color in (("slider", (255, 255, 255, 18)), ("thumb", (255, 255, 255, 90))):
        pieces = gt.slice_nine(_rounded(6, 24, 3, color), name, 3)
        for part in ("n", "c", "s"):
            files["%s_%s.png" % (name, part)] = pieces["%s_%s.png" % (name, part)]
    for name, data in files.items():
        with open(os.path.join(theme, name), "wb") as f:
            f.write(data)
    logos = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "logos")
    for cls in set(DEMO_CLASSES.values()) - {"manjaro"}:
        src = os.path.join(logos, cls + ".png")
        if os.path.isfile(src):
            Image.open(src).convert("RGBA").resize((64, 64), Image.LANCZOS).save(
                os.path.join(theme, "icons", cls + ".png"))
    data = {"theme": {"file": "/ventoy/theme/theme.txt", "gfxmode": "1920x1080"},
            "menu_class": [{"parent": "/" + f, "class": DEMO_CLASSES[f]} for f in dict.fromkeys(folders)
                           if f in DEMO_CLASSES]}
    with open(os.path.join(mount, "ventoy", "ventoy.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
