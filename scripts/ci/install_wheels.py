#!/usr/bin/env python3
"""Install the Milly and Teaching SDK wheels from the release manifest."""
import argparse
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import sysconfig


def install_tkinter(python_version):
    """Add tkinter for the --gui=true window. It is an OS package, so pip cannot install it.

    The SDK is already installed here: explain a problem, never fail.
    """
    try:
        import tkinter  # noqa: F401
        return
    except ImportError:
        pass
    problem = '[tkinter] The SDK is ready, but tkinter for --gui=true is not installed.'
    if sys.platform == 'linux' and sys.base_prefix == '/usr':
        # Without this, a minimal Ubuntu stops to ask for a time zone.
        command = ['sudo', 'env', 'DEBIAN_FRONTEND=noninteractive',
                   'apt-get', 'install', '-y', '--no-remove', f'python{python_version}-tk']
        states = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Status}\n'],
                                capture_output=True, text=True).stdout.split()
        # apt would also resume these. On a Jetson they can be kernel and bootloader packages.
        if {'half-installed', 'half-configured', 'unpacked'} & set(states):
            print(f'{problem} This system has unfinished package installs. Check: sudo dpkg --audit')
            return
        if os.geteuid() == 0:
            command = command[1:]
    elif sys.platform == 'darwin' and '/python@' in sys.base_prefix:  # Homebrew
        command = ['brew', 'install', f'python-tk@{python_version}']
    else:
        print(f'{problem} Use a Python that includes tkinter.')
        return
    if shutil.which(command[0]):
        print('[tkinter] Installing:', shlex.join(command), flush=True)
        # Keep the running Homebrew Python on disk if brew upgrades it.
        subprocess.run(command, env={**os.environ, 'HOMEBREW_NO_INSTALL_CLEANUP': '1'})
        if subprocess.run([sys.executable, '-c', 'import tkinter'], capture_output=True).returncode == 0:
            return
    print(f'{problem} Run: {shlex.join(command)}')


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
linux_arm64 = sys.platform == 'linux' and architecture in ('aarch64', 'arm64')
wheels = None
if sys.platform == 'win32' and architecture == 'win-amd64':
    folder, expected = 'dist/windows_x86_64/', 3
elif sys.platform == 'darwin' and architecture == 'arm64':
    folder, expected = 'dist/macos_arm64/', 2
elif linux_arm64:
    if (sys.maxsize <= 2**32 or sys.implementation.name != 'cpython'
            or sys.version_info.major != 3 or sys.version_info.minor not in range(10, 15)
            or sysconfig.get_config_var('Py_GIL_DISABLED')):
        raise SystemExit('Linux ARM64 requires a standard 64-bit CPython 3.10–3.14 build')
    folder, expected = 'dist/linux_aarch64/', 2
    wheels = [root/name for name in manifest['wheels']
              if name.startswith(folder) and '/' not in name.removeprefix(folder)]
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
if linux_arm64:
    # The same entry point is used by the Python and ROS installers.
    try:
        subprocess.run(['bash', str(root/'scripts/setup_gs_usb.sh')], check=True)
    except subprocess.CalledProcessError as exc:
        raise SystemExit('gs_usb setup failed. Resolve the error above and retry installation.') from exc
pip_install = [sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-input']
if args.user:
    pip_install.append('--user')
paths = [str(path) for path in wheels]
# A same-version local rebuild may have different wheel contents. Replace the
# reviewed wheel packages first without forcing third-party reinstalls.
subprocess.run([*pip_install, '--force-reinstall', '--no-deps', *paths], check=True)
subprocess.run([*pip_install, *paths], check=True)
install_tkinter(python_version)
