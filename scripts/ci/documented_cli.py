"""Read the public terminal examples. Never execute arbitrary Markdown as shell code."""
from pathlib import Path
import os
import re
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
GUIDES = {'linux': 'INSTALL_LINUX_AMD64.md', 'darwin': 'INSTALL_MACOS.md',
          'win32': 'INSTALL_WINDOWS.md'}
ARM_GUIDE = 'INSTALL_LINUX_ARM64.md'
# Ubuntu releases that CI and smoke runs check on ARM64 before the public guide may name
# them (no real-robot verification yet). Each reuses the documented release's commands
# with its own pip prefix. Remove an entry in the same change that documents the release.
ARM_UNDOCUMENTED = {'24.04': '22.04'}
LABELS = {'# Linux / macOS': ('linux', 'darwin'), '# Windows': ('win32',),
          '# Linux': ('linux',)}
PREFIX = 'examples/python/'
PRODUCT = ('--product-id', 'MILLY_ABCD')
PORT = ('--port', 'PORT')
SERIAL = ('-m', 'serial.tools.list_ports', '-v')
CHECK_PORT = ('-m', 'motomind_teaching.check_port')
BREAK = 'PIP_BREAK_SYSTEM_PACKAGES=1'


def launcher(system):
    return 'python' if system == 'win32' else 'python3'


def guide_text(root, name):
    path = root / 'docs' / name
    if not path.exists() and (root / 'scripts/release_ci').is_dir():
        path = root / name  # development tree
    return path.read_text(encoding='utf-8')


def blocks(root, name):
    text = guide_text(root, name)
    for match in re.finditer(r'^```(\w*)\n(.*?)^```$', text, re.M | re.S):
        language, body = match.groups()
        if language == 'python':
            continue
        line = text.count('\n', 0, match.start()) + 2
        yield f'{name}:{line}', language, body.replace('\\\n', ' ').splitlines()


def example_commands(root, system, *, guide=False):
    """Require every OS variant. Unknown or missing commands must fail, even in a venv."""
    name = 'SDK_python_guide.md' if guide else 'python_examples.md'
    expected = {'camera_preview': ()}
    if guide:
        expected['move_zero'] = ()
    else:
        expected.update({
            'discover_robots': (), 'motor_state_check': (*PRODUCT, '--duration', '5'),
            **{key: (*PRODUCT, '--gui=false') for key in (
                'move_j_test', 'move_p_test', 'move_mit_test', 'gravity_float')},
            'gripper_test': PRODUCT, 'ports': SERIAL[1:], 'dxl_only': PORT,
            'port_check': (*CHECK_PORT[1:], *PORT),
            'milly_teleop': (*PRODUCT, *PORT),
            'milly_teleop_gravity': (*PRODUCT, *PORT, '--gravity-compensation'),
        })
        if system == 'linux':
            expected['camera_by_path'] = ('--device', '/dev/v4l/by-path/pci-0000:80:14.0-usb-0:9:1.0-video-index0')
    commands = {}
    for where, language, lines in blocks(root, name):
        if language == 'text' and lines and lines[0].startswith(('torque =', 'Check the angles')):
            continue
        if not lines or lines[0] not in LABELS:
            raise ValueError(f'{where}: expected an OS comment')
        if system not in LABELS[lines[0]]:
            continue
        if language != ('powershell' if system == 'win32' else 'bash'):
            raise ValueError(f'{where}: unexpected shell for {system}')
        for line in lines[1:]:
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            argv = tuple(shlex.split(line))
            if len(argv) < 2 or argv[0] != launcher(system):
                raise ValueError(f'{where}: expected {launcher(system)} in {line}')
            target = argv[1]
            if target == '-m':
                key = 'port_check' if argv[1:3] == CHECK_PORT else 'ports'
            elif target == 'move_zero.py' and guide:
                key = 'move_zero'
            elif re.fullmatch(r'examples/python/[a-z_]+\.py', target) and (root/target).is_file():
                key = Path(target).stem
                if key == 'milly_teleop' and '--gravity-compensation' in argv:
                    key = 'milly_teleop_gravity'
                if key == 'camera_preview' and '--device' in argv:
                    key = 'camera_by_path'
            else:
                raise ValueError(f'{where}: invalid example path {target}')
            if key in commands or expected.get(key) != argv[2:]:
                raise ValueError(f'{where}: unexpected or duplicate command: {line}')
            commands[key] = argv
    missing = expected.keys() - commands.keys()
    if missing:
        raise ValueError(f'{name}: missing {system} commands: {sorted(missing)}')
    return commands


def install_commands(root, system, ubuntu=None, *, machine=None):
    """Select native commands by their OS comments, not by guessing from the pip flags."""
    is_arm = system == 'linux' and (machine or '').lower() in ('arm64', 'aarch64')
    name = ARM_GUIDE if is_arm else GUIDES[system]
    python = launcher(system)
    prefix = (BREAK,) if system == 'linux' and ubuntu == '24.04' else ()
    install = (python, 'scripts/ci/install_wheels.py', '--user')
    pip = (python, '-m', 'pip', 'install', '--user')
    camera = ('opencv-python>=4.8,<5',) if system == 'linux' else (
        'opencv-python>=4.13.0.92,<5', 'cv2-enumerate-cameras>=1.4,<2')
    expected = {'sdk': (*prefix, *install), 'camera': (*prefix, *pip, *camera),
                'discover': (python, PREFIX+'discover_robots.py')}
    port = {'win32': 'COM1', 'darwin': '/dev/cu.usbserial-1234',
            'linux': '/dev/ttyACM0'}[system]
    expected['ports'] = (python, *SERIAL)
    expected['port_check'] = (python, *CHECK_PORT, '--port', port)
    if system != 'win32':
        expected['port_access'] = (python, *CHECK_PORT, '--access-only', '--port', port)
    if system == 'linux':
        if is_arm:
            expected['gs_usb'] = ('bash', 'scripts/setup_gs_usb.sh')
            if ubuntu == '22.04':
                expected['humble'] = ('bash', 'scripts/setup_ros_humble.sh')
                expected['ros_env'] = ('source', 'scripts/ros_env.sh')
            expected['can_devices'] = ('ip', '-br', 'link', 'show', 'type', 'can')
            expected['can_list'] = (python, 'scripts/list_can_interfaces.py')
            expected['can_watch'] = (*expected['can_list'], '--watch')
            expected['discover_one'] = (*expected['discover'], '--interface', 'CAN_IF')
        else:
            expected['can_status'] = ('ip', '-details', 'link', 'show', 'can0')
        expected.update(teaching=(*prefix, *pip, 'dist/teaching/*.whl'),
                        can=('bash', 'scripts/set_can_interface.sh'),
                        camera_list=(python, PREFIX+'camera_preview.py', '--list'),
                        camera_group=('sudo', 'usermod', '-aG', 'video', '$USER'),
                        camera_start=(python, PREFIX+'camera_preview.py'))
        if is_arm:
            expected['can'] += ('CAN_IF',)
    else:
        if system == 'win32':
            expected['teaching'] = (*pip, 'dist/teaching/motomind_teaching_sdk-0.1.4-py3-none-any.whl')
        else:
            expected.update(dxl=(python, PREFIX+'dxl_only.py', '--port', port),
                            camera_list=(python, PREFIX+'camera_preview.py', '--list'),
                            camera_start=(python, PREFIX+'camera_preview.py', '--device', '1'))
    if is_arm and ubuntu in ARM_UNDOCUMENTED:
        if ubuntu in guide_text(root, name):
            raise ValueError(f'{name} mentions {ubuntu}; remove it from ARM_UNDOCUMENTED')
        install_commands(root, system, ARM_UNDOCUMENTED[ubuntu], machine=machine)
        return expected
    commands = {}
    for where, _, lines in blocks(root, name):
        active = True
        for line in lines:
            if line.startswith('# Ubuntu '):
                active = line.split()[2] == ubuntu
            elif line == '# 공통':
                active = True
            if not active or not line.strip() or line.lstrip().startswith('#'):
                continue
            argv = tuple(shlex.split(line))
            for key, wanted in expected.items():
                if argv == wanted:
                    if key in commands:
                        raise ValueError(f'{where}: duplicate {line}')
                    commands[key] = argv
            if 'examples/python/' in line and argv not in expected.values():
                raise ValueError(f'{where}: unexpected example: {line}')
    for key, wanted in expected.items():
        if key not in commands:
            raise ValueError(f'{name} {ubuntu or system}: missing command: {shlex.join(wanted)}')
    return commands


def guide_apt(root, section, ubuntu, *, machine):
    """The `sudo apt` commands a customer runs in one section of the Linux install guide."""
    name = ARM_GUIDE if machine.lower() in ('arm64', 'aarch64') else GUIDES['linux']
    if name == ARM_GUIDE:
        ubuntu = ARM_UNDOCUMENTED.get(ubuntu, ubuntu)
    body = re.search(rf'^## {re.escape(section)}\n(.*?)(?=^## |\Z)', guide_text(root, name), re.M | re.S)[1]
    commands = []
    for block in re.findall(r'^```bash\n(.*?)^```$', body, re.M | re.S):
        active = True
        for line in block.splitlines():
            if line.startswith('# '):
                active = not line.startswith('# Ubuntu ') or line.split()[2] == ubuntu
            elif active and line.startswith('sudo apt '):
                commands.append(shlex.split(line))
    if not any(command[2] == 'install' for command in commands):
        raise ValueError(f'{name}: no apt install command in {section}')
    return commands


def adapter_connected(python, env):
    """Only list USB devices. Checks must never talk to a robot that happens to be plugged in."""
    probe = ('import libusb_package as usb; '
             'print(len(list(usb.find(find_all=True, idVendor=0x1D50, idProduct=0x606F))))')
    return subprocess.check_output([python, '-c', probe], env=env, encoding='utf-8', timeout=30).strip() != '0'


def utf8_env(env):
    # Python pipes on Windows can default to the local code page even in a UTF-8 terminal.
    return {**env, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}


def check_launcher(env):
    # On Windows, CreateProcess can find the base interpreter beside the
    # running process before checking PATH. Match the user's shell explicitly.
    name = launcher(sys.platform)
    python = shutil.which(name, path=env.get('PATH', os.defpath))
    if not python:
        raise FileNotFoundError(f'{name} is missing from PATH')
    python = os.path.abspath(python)  # Preserve the virtual environment's symlink.
    probe = 'import sys;print(sys.prefix);print(sys.version.split()[0])'
    actual = subprocess.check_output([python, '-c', probe], env=utf8_env(env), encoding='utf-8').splitlines()
    if actual != [sys.prefix, sys.version.split()[0]]:
        raise RuntimeError(f'{python} on PATH resolves to {actual}, expected {sys.executable}')
    print(f'{name} on PATH: {actual}', flush=True)
    return python


def check_examples(root, env, *, isolated_linux=False):
    """Run real entry points with safe arguments before any test dependencies are added."""
    env = utf8_env(env)
    python = check_launcher(env)
    examples = example_commands(root, sys.platform)
    guide = example_commands(root, sys.platform, guide=True)
    # The saved move_zero.py program has no CLI parser. Run it only under fake_arm_io.
    assert guide['camera_preview'] == examples['camera_preview']
    for key, argv in examples.items():
        print('CLI:', shlex.join(argv), flush=True)
        argv = (python, *argv[1:])
        if key == 'ports':
            subprocess.run(argv, cwd=root, env=env, check=True, timeout=30)
            continue
        unplugged = isolated_linux
        if key == 'discover_robots' and sys.platform != 'linux':
            unplugged = not adapter_connected(python, env)
            if not unplugged:
                print('Unplugged discovery skipped: a USB-CAN adapter is connected', flush=True)
        if key == 'discover_robots' and unplugged:
            if isolated_linux and any(
                    path.read_text().strip() == '280' for path in Path('/sys/class/net').glob('*/type')):
                raise RuntimeError('Unplugged discovery requires a Linux container without CAN devices')
            result = subprocess.run(argv, cwd=root, env=env, capture_output=True,
                                    encoding='utf-8', timeout=30)
            if result.returncode != 1 or 'no robots found' not in result.stdout:
                raise RuntimeError(result.stdout + result.stderr)
            print('Unplugged discovery OK', flush=True)
        result = subprocess.run([*argv, '--help'], cwd=root, env=env,
                                stdout=subprocess.PIPE, encoding='utf-8', timeout=30, check=True)
        if '--help' not in result.stdout:
            raise RuntimeError(f'Missing CLI help for {argv[1]}')
    print(f'CLI passed: {len(examples)} examples, {len(guide)} guide commands checked', flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--validate']:
        for system in GUIDES:
            example_commands(ROOT, system)
            example_commands(ROOT, system, guide=True)
            for version in (('22.04', '24.04') if system == 'linux' else (None,)):
                install_commands(ROOT, system, version)
                if system == 'linux':
                    install_commands(ROOT, system, version, machine='aarch64')
        print('Validated OS-specific commands in INSTALL, Python examples and SDK guide.')
    elif not sys.argv[1:]:
        check_examples(ROOT, os.environ.copy())
    else:
        raise SystemExit('Usage: documented_cli.py [--validate]')
