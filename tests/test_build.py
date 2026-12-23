"""The PyInstaller options of tools/build.py point at files that exist, for
Linux and Windows, and leave nothing of the old interface in."""

import importlib.util
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load_build():
    spec = importlib.util.spec_from_file_location("build_tool", os.path.join(ROOT, "tools", "build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def values(args, flag):
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


def test_linux_and_windows_options():
    build = load_build()
    for platform, sep, icon, out in (("linux", ":", "icon.png", "linux"), ("win32", ";", "icon.ico", "windows")):
        args = build.pyinstaller_args(platform)
        assert values(args, "--icon")[0].endswith(icon) and os.path.isfile(values(args, "--icon")[0])
        assert values(args, "--distpath")[0].endswith(os.path.join("dist", out))
        datas = dict(d.rsplit(sep, 1) for d in values(args, "--add-data"))
        assert set(datas.values()) == {"data", "assets", "gui_qt/qml"}
        assert all(os.path.exists(src) for src in datas)
        assert args[-1].endswith("main.py") and "--onefile" in args


def test_every_checker_is_bundled():
    build = load_build()
    hidden = values(build.pyinstaller_args("linux"), "--hidden-import")
    mods = {f[:-3] for f in os.listdir(os.path.join(ROOT, "sources")) if f.endswith(".py") and f != "__init__.py"}
    assert mods and {"sources." + m for m in mods} <= set(hidden)


def test_the_old_interface_is_gone():
    assert not os.path.exists(os.path.join(ROOT, "gui"))
    for name in ("requirements.txt", "pyproject.toml", "requirements-lock.txt", "main.py"):
        text = open(os.path.join(ROOT, name), encoding="utf-8").read().lower()
        assert "customtkinter" not in text, name


def test_app_version_matches_pyproject():
    import tomllib
    from core.version import APP_VERSION
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        assert tomllib.load(f)["project"]["version"] == APP_VERSION
