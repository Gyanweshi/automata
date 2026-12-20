#!/usr/bin/env python3
"""Install Blender at the pinned LTS release (Linux tarball; Windows and macOS use their package managers).

    python scripts/blender_app.py install     # Linux: official tarball, checked against its SHA-256
    python scripts/blender_app.py where       # print the blender this machine would run and its version

Linux: unpacks to ~/opt/blender-<version> (BLENDER_INSTALL_DIR overrides ~/opt), links ~/.local/bin/blender,
points the desktop launcher at it and copies the newest older settings folder (~/.config/blender/<x.y>) when
the new version has none, which is what Blender's own "Load previous settings" does. Older installs are left
in place. Windows and macOS: winget or Homebrew (any 5.2 or later works for the Blender skills).
Standard library only; dependencies.toml (id blender) calls it.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess  # nosec B404 - runs blender --version and the OS package manager
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

VERSION = "5.2.6"  # LTS; move with dependencies.toml (id blender)
LINUX_SHA256 = "cb46b4a3f2cb033e4a1813d024ca5b184bd8738194e5aca8e6d313cd8a4cde4e"
URL = "https://download.blender.org/release/Blender{series}/blender-{version}-linux-x64.tar.xz"
OTHER = {
    "win32": ["winget", "install", "-e", "--accept-source-agreements", "--accept-package-agreements",
              "--id", "BlenderFoundation.Blender"],
    "darwin": ["brew", "install", "--cask", "blender"],
}


def series(version: str) -> str:
    return ".".join(version.split(".")[:2])


def install_linux() -> int:
    base = Path(os.environ.get("BLENDER_INSTALL_DIR") or Path.home() / "opt")
    target = base / f"blender-{VERSION}"
    if not (target / "blender").is_file():
        base.mkdir(parents=True, exist_ok=True)
        url = URL.format(series=series(VERSION), version=VERSION)
        print(f"blender: downloading {url}")
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            archive = Path(tmp) / "blender.tar.xz"
            h = hashlib.sha256()
            req = urllib.request.Request(url, headers={"User-Agent": "automata-deps"})
            with urllib.request.urlopen(req, timeout=600) as r, open(archive, "wb") as out:  # nosec B310 - fixed host
                for chunk in iter(lambda: r.read(1 << 20), b""):
                    h.update(chunk)
                    out.write(chunk)
            if h.hexdigest() != LINUX_SHA256:
                raise SystemExit(f"blender: checksum mismatch for {url}")
            with tarfile.open(archive, "r:xz") as tar:
                tar.extractall(tmp, filter="data")
            unpacked = next(p for p in Path(tmp).iterdir() if p.is_dir() and p.name.startswith("blender-"))
            unpacked.rename(target)
    link = Path.home() / ".local" / "bin" / "blender"
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(target / "blender")
    print(f"blender: {VERSION} in {target}, linked {link}")
    desktop(target)
    carry_settings()
    return 0


def desktop(target: Path) -> None:
    source = target / "blender.desktop"
    if not source.is_file():
        return
    apps = Path.home() / ".local" / "share" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    text = source.read_text(encoding="utf-8")
    text = re.sub(r"^Exec=.*$", f"Exec={target / 'blender'} %f", text, flags=re.M)
    text = re.sub(r"^Icon=.*$", f"Icon={target / 'blender.svg'}", text, flags=re.M)
    (apps / "blender.desktop").write_text(text, encoding="utf-8")
    print(f"blender: launcher {apps / 'blender.desktop'} opens {VERSION}")


def carry_settings() -> None:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "blender"
    new = config / series(VERSION)
    if new.exists() or not config.is_dir():
        return
    key = [int(x) for x in series(VERSION).split(".")]
    older = sorted((p for p in config.iterdir() if re.fullmatch(r"\d+\.\d+", p.name)
                    and [int(x) for x in p.name.split(".")] < key),
                   key=lambda p: [int(x) for x in p.name.split(".")])
    if older:
        shutil.copytree(older[-1], new, symlinks=True)
        print(f"blender: copied settings {older[-1].name} -> {new.name} (add-ons such as BlenderMCP come along)")


def where() -> int:
    exe = shutil.which("blender")
    if not exe:
        print("blender: not on PATH")
        return 1
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=120, check=False).stdout  # nosec B603
    print(f"blender: {exe} -> {out.splitlines()[0] if out else 'no version output'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["install", "where"])
    a = ap.parse_args(argv)
    if a.cmd == "where":
        return where()
    if sys.platform.startswith("linux"):
        return install_linux()
    command = OTHER.get(sys.platform)
    if not command or not shutil.which(command[0]):
        print(f"blender: install Blender {series(VERSION)} or later from blender.org")
        return 1
    return subprocess.run(command, check=False).returncode  # nosec B603


if __name__ == "__main__":
    sys.exit(main())
