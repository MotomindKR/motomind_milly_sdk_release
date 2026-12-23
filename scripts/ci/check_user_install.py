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
from xml.etree import ElementTree

from documented_cli import (BREAK, ROOT, check_examples, check_launcher, guide_apt, install_commands,
                            launcher, utf8_env)
from windows_runtime import check_wheels


def refuse_skipped_tests(report):
    """Everything is installed in the clean run, so a skipped test would hide a missing check."""
    skipped = [case.get('name') for case in ElementTree.parse(report).iter('testcase')
               if case.find('skipped') is not None]
    if skipped:
        raise RuntimeError(f'Skipped on a complete install: {skipped}')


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
                               'if [ "$1" = "-o" ]; then echo "link/${CAN_TEST_KIND:-can}"; exit 0; fi\n'
                               'exit "${CAN_TEST_EXIT:-0}"\n')
            command.chmod(0o755)
        fake_env = {**env, 'PATH': f"{directory}:{env['PATH']}", 'CAN_TEST_LOG': str(log)}
        iface = 'arm-left' if 'can_list' in commands else 'can0'
        script = tuple(iface if s == 'CAN_IF' else s for s in commands['can'])
        subprocess.run(script, cwd=root, env=fake_env, check=True)
        expected = [
            f'ip -o link show dev {iface} type can',
            f'sudo ip link set dev {iface} down',
            f'sudo ip link set dev {iface} txqueuelen 10000',
            f'sudo ip link set dev {iface} type can bitrate 1000000',
            f'sudo ip link set dev {iface} up',
            f'ip link show dev {iface}',
        ]
        if 'can_status' in commands:
            subprocess.run(commands['can_status'], cwd=root, env=fake_env, check=True)
            expected.append(f'ip -details link show {iface}')
        assert log.read_text().splitlines() == expected
        log.write_text('')
        failure = subprocess.run(script, cwd=root, env={**fake_env, 'CAN_TEST_EXIT': '1'},
                                 encoding='utf-8', capture_output=True)
        assert failure.returncode == 1 and 'Set DONE' not in failure.stdout
        assert log.read_text().splitlines() == [f'ip -o link show dev {iface} type can',
                                               f'sudo ip link set dev {iface} down']
        log.write_text('')
        wrong_type = subprocess.run(script, cwd=root, env={**fake_env, 'CAN_TEST_KIND': 'ether'},
                                    capture_output=True)
        assert wrong_type.returncode == 2
        assert log.read_text().splitlines() == [f'ip -o link show dev {iface} type can']
        for name in ('', '--help', 'can0 up', 'can1;'):
            log.write_text('')
            result = subprocess.run(['bash', 'scripts/set_can_interface.sh', name],
                                    cwd=root, env=fake_env, capture_output=True)
            assert result.returncode == 2 and not log.read_text()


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
        subprocess.run(argv, cwd=root, env=target, check=True, timeout=600)

    def run(*args):
        subprocess.run([python, *map(str, args)], cwd=root, env=env, check=True)

    def pip_check():
        return subprocess.run([python, '-m', 'pip', 'check'],
                              cwd=root, env=env, encoding='utf-8', stdout=subprocess.PIPE)

    # With sudo (run_clean_install.sh), system packages come only from the guide and the installer.
    clean = args.distro and shutil.which('sudo')

    def documented_apt(section):
        if not clean:
            return
        release = platform.freedesktop_os_release()['VERSION_ID']
        for command in guide_apt(root, section, release, machine=platform.machine()):
            print('INSTALL:', *command, flush=True)
            subprocess.run(command, check=True, timeout=600)

    documented_apt('Python SDK')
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
    if sys.platform != 'linux' or clean:
        run('-c', 'import tkinter')  # added by the installer when this Python lacks it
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

    if sys.platform == 'linux':
        # Construct the native SocketCAN transport without opening an interface.
        run('-c', 'from motomind_milly import _core, profile; '
            'config, _ = profile.load_robot_profile("MILLY_CI"); '
            '_core.make_motor_manager(config); print("SocketCAN manager OK (unopened)")')
        if args.distro and 'can_devices' in commands:
            documented('can_devices')
            if not shutil.which('lsusb'):
                raise RuntimeError('ARM64 USB diagnostics require usbutils')
        if 'can_list' in commands and not args.source:
            documented('can_list')
            run(*commands['can_watch'][1:], '--help')
    check_examples(root, env, isolated_linux=args.distro)
    # Verify the installed console executable even if the user scripts directory is off PATH.
    script_path = ('import sysconfig; '
                   'print(sysconfig.get_path("scripts", scheme=sysconfig.get_preferred_scheme("user")))')
    scripts = subprocess.check_output([python, '-c', script_path], env=env, encoding='utf-8').strip()
    cli = Path(scripts) / ('teaching-check-port.exe' if sys.platform == 'win32' else 'teaching-check-port')
    subprocess.run([cli, '--help'], cwd=root, env=env, check=True, timeout=15)
    if sys.platform != 'win32':
        master, client = os.openpty()
        try:
            # Never send a DXL packet to a machine's real serial devices.
            port = os.ttyname(client)
            run(*commands['port_access'][1:-1], port)
            subprocess.run([cli, '--access-only', '--port', port], cwd=root, env=env, check=True, timeout=15)
        finally:
            os.close(client)
            os.close(master)
    if not args.quick:
        if sys.platform == 'linux' and not args.source:
            check_can_setup(root, env, commands)
        documented('sdk')
        check_dependencies()
        if 'teaching' in commands:
            with disposable_site('milly-teaching-site-') as base:
                teaching = {**env, 'PYTHONUSERBASE': base}
                documented('teaching', target=teaching)
                subprocess.run([python, '-c', 'import motomind_teaching'], env=teaching, check=True)
        documented_apt('USB 카메라')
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
    tests = ['scripts/ci/test_readme_examples.py', 'scripts/ci/test_python_guide.py',
             'scripts/ci/test_teaching_port.py']
    if 'gs_usb' in commands and not args.quick:
        tests.append('scripts/ci/test_gs_usb.py')
    if args.quick:
        tests += ['-k', 'test_virtual_robot_feedback or test_discover_robots or test_dxl_only or test_teaching_port or test_milly_teleop or test_camera_linux_access']
    screen = []
    if clean:
        # A virtual screen brings its own libraries, so add it only after every documented step.
        subprocess.run(['sudo', 'env', 'DEBIAN_FRONTEND=noninteractive',
                        'apt-get', 'install', '-y', 'xvfb', 'xauth'], check=True)
        screen = ['xvfb-run', '-a']
    report = Path(env['PYTHONUSERBASE'])/'pytest.xml'
    subprocess.run([*screen, python, '-m', 'pytest', '-q', '-rs', '-p', 'no:cacheprovider',
                    f'--junitxml={report}', *tests], cwd=root, env=env, check=True)
    if clean:
        refuse_skipped_tests(report)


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
    commands = install_commands(ROOT, sys.platform, ubuntu, machine=platform.machine())
    with disposable_site('milly-user-site-') as user_base:
        env = utf8_env(os.environ)
        for key in ('PYTHONNOUSERSITE', 'PYTHONPATH', 'PIP_BREAK_SYSTEM_PACKAGES'):
            env.pop(key, None)
        env.update(PYTHONUSERBASE=user_base, PYTHONDONTWRITEBYTECODE='1',
                   MOTOMIND_MILLY_LOG_DIR=str(Path(user_base) / 'logs'))
        check_install(ROOT, env, commands, args)


if __name__ == '__main__':
    main()
