#!/usr/bin/env python3
"""Exercise the documented per-user Python install in a disposable user site."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from documented_cli import BREAK, ROOT, check_examples, check_launcher, install_commands, launcher, utf8_env
from windows_runtime import check_wheels


@contextmanager
def disposable_site(prefix):
    """Windows can briefly keep imported native extensions locked after child exit."""
    directory = tempfile.mkdtemp(prefix=prefix)
    try:
        yield directory
    finally:
        for attempt in range(7):
            try:
                shutil.rmtree(directory)
                break
            except PermissionError as exc:
                if getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == 6:
                    raise
                print(f'Waiting for Windows to release {exc.filename}', flush=True)
                time.sleep(0.25 * 2**attempt)


def check_can_setup(root, env, commands):
    with tempfile.TemporaryDirectory(prefix='milly-can-commands-') as directory:
        directory = Path(directory)
        log = directory / 'commands'
        for name in ('sudo', 'ip'):
            command = directory / name
            command.write_text('#!/bin/sh\nprintf "%s\\n" "${0##*/} $*" >> "$CAN_TEST_LOG"\n'
                               'exit "${CAN_TEST_EXIT:-0}"\n')
            command.chmod(0o755)
        fake_env = {**env, 'PATH': f"{directory}:{env['PATH']}", 'CAN_TEST_LOG': str(log)}
        script = commands['can']
        subprocess.run(script, cwd=root, env=fake_env, check=True)
        subprocess.run(commands['can_status'], cwd=root, env=fake_env, check=True)
        assert log.read_text().splitlines() == [
            'sudo ip link set can0 down',
            'sudo ip link set can0 txqueuelen 10000',
            'sudo ip link set can0 type can bitrate 1000000',
            'sudo ip link set up can0',
            'ip link show can0', 'ip -details link show can0',
        ]
        log.write_text('')
        failure = subprocess.run(script, cwd=root, env={**fake_env, 'CAN_TEST_EXIT': '1'},
                                 encoding='utf-8', capture_output=True)
        assert failure.returncode == 1 and 'Set DONE' not in failure.stdout
        assert log.read_text().splitlines() == ['sudo ip link set can0 down']


def check_install(root, env, commands, args):
    python = check_launcher(env)

    def documented(key, *, target=env):
        argv = commands[key]
        if argv[0] == BREAK:
            target = {**target, 'PIP_BREAK_SYSTEM_PACKAGES': '1'}
            argv = argv[1:]
        if argv[0] == launcher(sys.platform):
            argv = (python, *argv[1:])
        if argv[-1] == 'dist/teaching/*.whl':
            wheel, = (root / 'dist/teaching').glob('*.whl')
            argv = (*argv[:-1], str(wheel))
        print('INSTALL:', *commands[key], flush=True)
        subprocess.run(argv, cwd=root, env=target, check=True, timeout=300)

    def run(*args):
        subprocess.run([python, *map(str, args)], cwd=root, env=env, check=True)

    def pip_check():
        return subprocess.run([python, '-m', 'pip', 'check'],
                              cwd=root, env=env, encoding='utf-8', stdout=subprocess.PIPE)

    baseline = pip_check()
    if baseline.returncode not in (0, 1) or not baseline.stdout:
        baseline.check_returncode()
    existing_problems = set(baseline.stdout.splitlines()) if baseline.returncode else set()
    if existing_problems:
        print('Pre-existing system Python dependency issues:', *sorted(existing_problems), sep='\n', flush=True)

    def check_dependencies():
        result = pip_check()
        print(result.stdout, end='', flush=True)
        if result.returncode == 1 and result.stdout and set(result.stdout.splitlines()) <= existing_problems:
            return
        result.check_returncode()

    # The first SDK install must work without Teaching SDK, OpenCV or pytest preinstalled.
    documented('sdk')
    run('-c', """
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path
import site
import motomind_milly._core as core

path = Path(core.__file__).resolve()
assert path.name == '_core' + EXTENSION_SUFFIXES[0], path
assert path.is_relative_to(Path(site.getusersitepackages()).resolve()), path
print(f'Native core loaded directly: {path}')
""")
    check_dependencies()
    run('-c', """
from pathlib import Path
import site
import motomind_milly as sdk
import motomind_robot_model as model
import motomind_teaching as teaching
import pinocchio

root = Path(site.getusersitepackages()).resolve()
for module in (sdk, model, teaching, pinocchio):
    assert Path(module.__file__).resolve().is_relative_to(root), module.__file__
print(sdk.__version__, model.__version__)
""")

    check_examples(root, env, isolated_linux=args.distro)
    if not args.quick:
        if sys.platform == 'linux':
            port, client = os.openpty()
            try:
                # Fresh terminals may need the documented user bin directory on PATH.
                bin_dir = Path(env['PYTHONUSERBASE']) / 'bin'
                with_bin = {**env, 'PATH': f"{bin_dir}{os.pathsep}{env['PATH']}"}
                subprocess.run([*commands['port_check'][:-1], os.ttyname(client)],
                               cwd=root, env=with_bin, check=True)
            finally:
                os.close(client)
                os.close(port)
            if not args.source:
                check_can_setup(root, env, commands)
        documented('sdk')
        check_dependencies()
        if 'teaching' in commands:
            with disposable_site('milly-teaching-site-') as base:
                teaching = {**env, 'PYTHONUSERBASE': base}
                documented('teaching', target=teaching)
                subprocess.run([python, '-c', 'import motomind_teaching'], env=teaching, check=True)
        documented('camera')
        check_dependencies()
        run('-c', 'import cv2; print(cv2.__version__)')
        if sys.platform != 'linux':
            run('-c', 'from cv2_enumerate_cameras import enumerate_cameras')

    # Only add test dependencies after the end-user installation and CLI smoke.
    if commands['sdk'][0] == BREAK:
        env['PIP_BREAK_SYSTEM_PACKAGES'] = '1'
    run('-m', 'pip', 'install', '--user', '--only-binary=:all:', 'pytest>=7,<9')
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    tests = ['scripts/ci/test_readme_examples.py', 'scripts/ci/test_python_guide.py']
    if args.quick:
        tests += ['-k', 'test_discover_robots or test_dxl_only or test_milly_teleop or test_camera_linux_access']
    run('-m', 'pytest', '-q', '-p', 'no:cacheprovider', *tests)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distro', action='store_true', help='Require clean Ubuntu without a python alias')
    parser.add_argument('--source', action='store_true', help='Development Docker image without release CAN script')
    parser.add_argument('--quick', action='store_true', help='Additional CPython versions in the wheel matrix')
    args = parser.parse_args()
    if sys.prefix != sys.base_prefix:
        raise SystemExit('Run with the documented non-venv interpreter.')
    ubuntu = None
    if sys.platform == 'linux':
        release = platform.freedesktop_os_release()
        ubuntu = release['VERSION_ID']
        if release['ID'] != 'ubuntu' or ubuntu not in ('22.04', '24.04'):
            raise SystemExit('Expected Ubuntu 22.04 or 24.04')
    if args.distro:
        version = {'22.04': (3, 10), '24.04': (3, 12)}.get(ubuntu)
        if sys.prefix != '/usr' or sys.version_info[:2] != version or shutil.which('python'):
            raise SystemExit('Expected Ubuntu system python3, without a python command')
    if sys.platform == 'win32':
        check_wheels((ROOT/'dist/windows_x86_64').glob('*.whl'))
    commands = install_commands(ROOT, sys.platform, ubuntu)
    with disposable_site('milly-user-site-') as user_base:
        env = utf8_env(os.environ)
        for key in ('PYTHONNOUSERSITE', 'PYTHONPATH', 'PIP_BREAK_SYSTEM_PACKAGES'):
            env.pop(key, None)
        env.update(PYTHONUSERBASE=user_base, PYTHONDONTWRITEBYTECODE='1',
                   MOTOMIND_MILLY_LOG_DIR=str(Path(user_base) / 'logs'))
        check_install(ROOT, env, commands, args)


if __name__ == '__main__':
    main()
