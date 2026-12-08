"""Install registered audio apps; Linux bundles support a separate data drive.

Called by deps.py through dependencies.toml. AUDIO_APPS_DIR selects storage.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile
import tomllib
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def squashfs_offset(data: bytes) -> int:
    """Find a version-4 SquashFS superblock, not a magic string in ELF code."""
    start = 0
    while (offset := data.find(b'hsqs', start)) >= 0:
        if offset + 96 <= len(data) and struct.unpack_from('<H', data, offset + 28)[0] == 4:
            return offset
        start = offset + 4
    raise ValueError('AppImage has no SquashFS v4 superblock')


def desktop_quote(value: str) -> str:
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%') + '"'


def install(app: str) -> None:
    config = tomllib.loads((ROOT / 'dependencies.toml').read_text(encoding='utf-8'))['audio_apps'][app]
    target = Path(os.environ.get('AUDIO_APPS_DIR', str(Path.home() / 'Applications' / 'Audio'))).expanduser().resolve()
    if sys.platform == 'win32':
        subprocess.run(['winget', 'install', '-e', '--id', config['winget'],
                        '--location', str(target / app), '--accept-source-agreements',
                        '--accept-package-agreements'], check=True)
        return
    if sys.platform == 'darwin':
        raise SystemExit('Custom-drive installation is not supported on macOS; use the official macOS installer.')
    if sys.platform != 'linux' or platform.machine() not in ('x86_64', 'amd64'):
        raise SystemExit('This registered AppImage requires Linux x86_64.')
    target.mkdir(parents=True, exist_ok=True)
    bundle = target / f"{app}-{config['version']}.AppImage"
    cached = Path(tempfile.gettempdir()) / bundle.name
    existing = bundle if bundle.exists() else cached
    if existing.exists():
        data = existing.read_bytes()
    else:
        with urllib.request.urlopen(config['url'], timeout=120) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != config['sha256']:
        raise SystemExit(f'{app}: checksum mismatch; no installation performed')
    offset = squashfs_offset(data)
    if not bundle.exists():
        with bundle.open('xb') as stream:
            stream.write(data)
    # NTFS may mask executable bits. Run only the tiny ELF runtime from home;
    # TARGET_APPIMAGE makes it mount and execute the verified HDD payload.
    launch_dir = Path.home() / '.local' / 'share' / 'automata-audio'
    launch_dir.mkdir(parents=True, exist_ok=True)
    runtime = launch_dir / f"{app}-{config['version']}-runtime"
    runtime.write_bytes(data[:offset])
    runtime.chmod(0o755)
    apps = Path.home() / '.local' / 'share' / 'applications'
    apps.mkdir(parents=True, exist_ok=True)
    command = ' '.join(['/usr/bin/env', desktop_quote('TARGET_APPIMAGE=' + str(bundle)), desktop_quote(str(runtime))])
    desktop = apps / f'automata-{app}.desktop'
    desktop.write_text('[Desktop Entry]\nType=Application\n' +
                       f"Name={config['name']} (HDD)\nExec={command} %F\n" +
                       'Terminal=false\nCategories=AudioVideo;Audio;\n', encoding='utf-8')
    print(f'Installed {bundle}; runtime {runtime}; launcher {desktop}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', choices=['audacity', 'lmms'])
    install(parser.parse_args().app)
