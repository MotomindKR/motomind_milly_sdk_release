#!/usr/bin/env python3
"""Install the Milly and Teaching SDK wheels from the release manifest."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--with-teaching', action='store_true', help=argparse.SUPPRESS)
p.add_argument('--user', action='store_true', help='install into the current Python user site')
args = p.parse_args()
root = Path(__file__).resolve().parents[2]
if not args.user:
    os.environ['PYTHONNOUSERSITE'] = '1'
manifest = json.loads((root/'.github/release_manifest.json').read_text())
python_version = f'{sys.version_info.major}.{sys.version_info.minor}'
# Windows may run x64 Python under emulation on an ARM64 host.
architecture = sysconfig.get_platform() if sys.platform == 'win32' else platform.machine().lower()
wheels = None
if sys.platform == 'win32' and architecture == 'win-amd64':
    folder, expected = 'dist/windows_x86_64/', 3
elif sys.platform == 'darwin' and architecture == 'arm64':
    folder, expected = 'dist/macos_arm64/', 2
elif sys.platform == 'linux' and architecture == 'x86_64':
    native = 'dist/linux_x86_64/'
    combined = [root/name for name in manifest['wheels']
                if name.startswith(native) and '/' not in name.removeprefix(native)]
    folder, expected = (native if combined else f'{native}python{python_version}/'), 2
    wheels = combined or None
else:
    raise SystemExit(f'unsupported operating system or architecture: {sys.platform} {architecture}')
if wheels is None:
    wheels = [root/name for name in manifest['wheels'] if name.startswith(folder)]
if len(wheels) != expected:
    raise SystemExit(f'unsupported interpreter or incomplete manifest: {folder}')
teaching = [root/name for name in manifest['wheels'] if name.startswith('dist/teaching/')]
if len(teaching) != 1:
    raise SystemExit('expected one Teaching SDK wheel in the release manifest')
wheels.extend(teaching)
pip_install = [sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-input']
if args.user:
    pip_install.append('--user')
paths = [str(path) for path in wheels]
# A same-version local rebuild may have different wheel contents. Replace the
# reviewed wheel packages first without forcing third-party reinstalls.
subprocess.run([*pip_install, '--force-reinstall', '--no-deps', *paths], check=True)
subprocess.run([*pip_install, *paths], check=True)
