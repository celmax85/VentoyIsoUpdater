🇬🇧 **English** · 🇫🇷 [Français](README.fr.md)

# VentoyIsoUpdater

A desktop app (PySide6 / Qt Quick) for managing Ventoy USB keys: checks for ISO updates, downloads with integrity verification, creates Ventoy drives, keeps them in line with profiles, and customizes the Ventoy boot menu.

## Features

- **Automatic detection** of mounted Ventoy drives (Linux and Windows)
- **Version checking** across 64 distribution checkers (123 registered variants: editions, architectures) — Ubuntu, Fedora, Debian, Arch, TrueNAS, Proxmox, etc. x86_64 is the priority target; 13 distros that publish a genuine, generic ARM64 ISO (not a device-specific SBC image) get a separate, clearly labeled "(ARM64)" entry — see the supported distributions list below.
- **ISO downloads** with a progress bar and **real checksum verification** (SHA256/SHA512/MD5/SHA1, whichever the upstream source publishes — not just a checkbox)
- **Version browser**: pick a specific version to download
- **Automatic `ventoy.json` updates**: new folders are registered as `menu_class` entries
- **Add ISOs by need** ("Repair a PC", "Try Linux", "Install Windows"…), with ready-made selections and a search across the 123 distributions
- **Create a Ventoy drive** from a blank USB key in a guided four-step wizard
- **Profiles**: the list of ISOs a drive should always carry (latest version, latest LTS or a pinned version), compared against the drive and fixed in one click; exported as a small `.ventoyprofile` file
- **Boot menu editor**: live preview of the Ventoy GRUB2 theme at several resolutions, click an element to edit it (background, title, menu frame and its nine-slice images, selection, icons, countdown, fonts…), theme import/export as `.zip`, saved to the drive with a `.bak` backup
- **Logos**: automatic download after each ISO, bulk sync
- **Everywhere search** (Ctrl K): ISOs on the drive, systems to add, profiles, drives, actions and settings
- **Bilingual interface**: French / English, switched instantly; light, dark or system theme; three text sizes; keyboard shortcuts; contrasts checked against WCAG AA
- **Persistent preferences**: download folder, speed limit, sounds, last-used drive

## Requirements

- Python 3.11+
- The Python dependencies listed in `requirements.txt` (PySide6-Essentials brings Qt itself)
- **Linux, under X11 only**: Qt 6 needs `libxcb-cursor0` (`sudo apt install libxcb-cursor0` / `sudo dnf install xcb-util-cursor`); Wayland sessions don't. The packaged builds already include it.

## Installation (from source)

```bash
git clone https://github.com/celmax85/VentoyIsoUpdater
cd VentoyIsoUpdater
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Build — a standalone executable per platform

**Important: PyInstaller does not cross-compile.** It produces an executable for the OS *it runs on* — you cannot generate a Windows `.exe` from Linux (except via Wine), or vice versa. Run the matching script on each target platform.

### Linux

```bash
./build.sh
# → dist/linux/VentoyIsoUpdater  (single executable, ~95 MB)
```

This script bundles Python, Qt (the QML interface, its plugins, the fonts, sounds and logos) and the 64 `sources/` checkers directly into the binary; the PyInstaller options live in `tools/build.py`, shared with `build.bat`. At runtime it only depends on universal system libraries (`libc`, `libz`, OpenGL/EGL, fontconfig), not on an installed Qt. It therefore runs as-is on most recent x86_64 distributions regardless of which one it was built on (the only real constraint is the `glibc` version: a binary built on a very recent distro may refuse to start on a much older one — standard practice for any Linux packaging, not a limitation of this project).

**The produced binary is unique and identical no matter which distribution format is chosen afterward** — `.deb`, `.rpm`, `.AppImage` are *not* separate builds, they're four different ways of packaging that same executable for each distro family's package manager:

| Script | Format | Target | Requires |
|---|---|---|---|
| `package_deb.sh` | `.deb` | Debian, Ubuntu, Mint, Pop!_OS… | `dpkg-deb` (present by default) |
| `package_rpm.sh` | `.rpm` | Fedora, RHEL, openSUSE, Rocky… | `rpm-build` (`sudo dnf install rpm-build`) |
| `package_appimage.sh` | `.AppImage` | **Universal** — nearly any distro, no install | Nothing (downloads `appimagetool` on first run) |
| `install.sh` | Direct copy | Any distro | Nothing — installs into `~/.local/bin` + menu entry, no root needed |

If you're unsure which format reaches the widest audience: the AppImage.

### Windows

Must be run **on Windows** (or via Wine from Linux):

```bat
build.bat
:: → dist\windows\VentoyIsoUpdater.exe
```

Then, pick one:
- `package_zip_win.bat` → a portable `.zip`, no install
- `package_installer_win.bat` → a classic `.exe` installer, requires [Inno Setup 6+](https://jrsoftware.org/isdl.php) installed on the build machine

### macOS

No build script provided yet — `python main.py` works, but no `.app`/`.dmg` is generated automatically.

### Automated builds and releases (GitHub Actions)

Two workflows run on GitHub-hosted runners (no manual build needed):

- **`.github/workflows/ci.yml`** — on every push/PR to `main`: tests (Python 3.11/3.12/3.13) + dependency audit (`pip-audit`).
- **`.github/workflows/release.yml`** — on every `vX.Y.Z` tag pushed: builds Linux (`.deb`/`.rpm`/`.AppImage`) on `ubuntu-latest` **and** Windows (portable `.zip` + `.exe` installer via Inno Setup) on `windows-latest` — two real machines of each OS, no cross-compilation — then automatically publishes a [GitHub Release](../../releases) with all packages attached.

To publish a new version:

```bash
git tag v1.2.3
git push origin v1.2.3
```

## Project structure

```
VentoyIsoUpdater/
├── main.py                  # Entry point (python main.py --help: demo mode, theme, language…)
├── gui_qt/                  # Interface (PySide6 / Qt Quick)
│   ├── app.py               # Start-up, wiring of the objects exposed to QML
│   ├── bridge/              # Python ↔ QML: drives, session, downloads, profiles, theme editor, search…
│   ├── qml/                 # Pages and components
│   ├── i18n.py              # French → English translations
│   └── demo.py              # --demo: the sample situation of the mockups
├── core/
│   ├── ventoy_scanner.py    # Ventoy drive detection and ISO scanning
│   ├── version_checker.py   # Version-check orchestration
│   ├── downloader.py        # Downloads with progress + checksum
│   ├── ventoy_installer.py  # Installing Ventoy on a blank drive
│   ├── iso_manager.py       # ISO file management
│   ├── theme_manager.py     # GRUB2 theme files on the drive
│   ├── grub_theme.py        # theme.txt parser/editor, preview rendering
│   ├── profiles.py          # Profiles and their comparison with a drive
│   ├── i18n.py              # Translation of core's own messages
│   └── preferences.py       # Persistent preferences
├── sources/                 # Per-distro version checkers (64 files)
│   ├── base.py               # BaseChecker ABC + VersionInfo
│   ├── _checksum.py          # Checksum-fetching helpers (GNU/BSD)
│   ├── _github.py            # GitHub releases helper
│   ├── ubuntu.py
│   ├── fedora.py
│   └── ...
├── data/
│   └── distros.json         # Distribution registry
├── assets/
│   ├── icon.png             # App icon
│   ├── fonts/               # Inter, JetBrains Mono
│   ├── sounds/              # done.wav, error.wav (tools/make_sounds.py)
│   └── logos/               # Bundled logos (Pop!_OS, Proxmox, etc.)
├── requirements.txt
├── requirements-lock.txt    # Pinned versions, for reproducible builds
├── pyproject.toml
├── build.sh / build.bat     # → tools/build.py (PyInstaller)
└── LICENSE
```

## Supported distributions

Ubuntu (+ Kubuntu/Xubuntu/Lubuntu/Ubuntu MATE/Budgie/Studio), Debian, LMDE, Fedora (Workstation/Server/KDE/Silverblue/Kinoite/Spins), Arch, Manjaro, EndeavourOS, CachyOS, Garuda (10 editions), Linux Mint, Pop!_OS, Zorin, elementary, deepin, openSUSE, Solus, Void Linux, Slackware, Gentoo, NixOS, MX Linux, antiX, Linux Lite, Peppermint, Q4OS, PCLinuxOS, Mageia, VanillaOS, SparkyLinux, Kali, Parrot, BlackArch, Qubes, Tails, Whonix, CentOS Stream, AlmaLinux, Rocky, Oracle Linux, TrueNAS SCALE, Univention UCS, Proxmox VE, pfSense, OPNsense, FreeBSD, OpenBSD, NetBSD, DragonFlyBSD, GhostBSD (3 editions), Bazzite, Nobara, Batocera, ChimeraOS, Lakka, Windows 10/11 (official ISOs downloaded by hand, version and integrity checked against Microsoft's published hashes), Windows Server 2025/2022/2019 (evaluation ISOs, downloaded and renamed automatically), Hirens Boot CD, Clonezilla, GParted, SystemRescue, Memtest86+, Zentyal.

Nearly all ISOs downloaded through the app are checksum-verified (SHA256, SHA512, MD5, or SHA1, depending on what each distribution publishes) — see `SECURITY.md` for details on what is and isn't covered.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the version history.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), in particular for adding a distribution.

## Security

Found a vulnerability? See [SECURITY.md](SECURITY.md) — please don't open a public issue.

## License

MIT — see [LICENSE](LICENSE)
