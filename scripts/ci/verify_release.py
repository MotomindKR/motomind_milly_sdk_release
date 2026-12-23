#!/usr/bin/env python3
"""Validate a generated release bundle without importing SDK code or opening CAN."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from email.parser import BytesParser

import yaml

if __package__:
    from .windows_runtime import WINDOWS_ABIS, WINDOWS_WHEEL_TAG, check_wheels
else:
    from windows_runtime import WINDOWS_ABIS, WINDOWS_WHEEL_TAG, check_wheels

LOCAL_ONLY_NAMES = {'.DS_Store', '.milly-sdk-examples-generated', '.milly-sdk-ros-generated', 'RELEASE_REVIEW.md'}
LOCAL_BUILD_DIRS = {'.git', '.venv', '.venv_ci', '.venv_ros', '.ci-results', 'build', 'install',
                    'log', 'logs', '__pycache__', '.pytest_cache'}
WINDOWS_EXTENSIONS = tuple(f'.{abi}-win_amd64.pyd' for abi in WINDOWS_ABIS)
WINDOWS_PYTHON = '>=3.10,<3.15'
UNIX_ABIS = tuple(f'cp3{minor}' for minor in range(10, 15))
LINUX_WHEEL_TAG = f"{'.'.join(UNIX_ABIS)}-{'.'.join(UNIX_ABIS)}-linux_x86_64"
LINUX_EXTENSIONS = tuple(f'.cpython-{abi[2:]}-x86_64-linux-gnu.so' for abi in UNIX_ABIS)
LINUX_ARM64_PLATFORM = 'manylinux_2_28_aarch64'
LINUX_ARM64_WHEEL_TAG = f"{'.'.join(UNIX_ABIS)}-{'.'.join(UNIX_ABIS)}-{LINUX_ARM64_PLATFORM}"
LINUX_ARM64_EXTENSIONS = tuple(f'.cpython-{abi[2:]}-aarch64-linux-gnu.so' for abi in UNIX_ABIS)
ELF64_LE = b'\x7fELF\x02\x01\x01'
ET_DYN = 3
EM_AARCH64 = 183
MACOS_WHEEL_TAG = f"{'.'.join(UNIX_ABIS)}-{'.'.join(UNIX_ABIS)}-macosx_14_0_arm64"
MACOS_EXTENSIONS = tuple(f'.cpython-{abi[2:]}-darwin.so' for abi in UNIX_ABIS)
TRACKING_NAME = re.compile(
    r'^(?:tracking_|test_tracking_|setup_tracking_dev(?:[._-]|$)|milly[-_]tracking(?:[._-]|$)'
    r'|(?:ik_preview|dev_gravity)(?:[._-]|$))',
    re.IGNORECASE)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_no_tracking_paths(names):
    """The private tracking preview must stay outside every release surface."""
    leaked = sorted(name for name in names
                    if any(TRACKING_NAME.match(part) for part in name.replace('\\', '/').split('/')))
    assert not leaked, f'development-only tracking artifacts in release: {leaked}'


def verify_no_tracking_tree(root):
    # Local environments/build outputs are not distributed by the manifest writer.
    for folder, directories, files in os.walk(root):
        directories[:] = [name for name in directories if name not in LOCAL_BUILD_DIRS]
        verify_no_tracking_paths((Path(folder)/name).relative_to(root).as_posix()
                                 for name in (*directories, *files))


def verify_compiled_wheel(names, prefix, extensions=('.so',), extra_modules=()):
    verify_no_tracking_paths(names)
    launchers = {'identity', 'monitor', '_isolated_model', '_position_gui_process'}
    allowed = {'__init__.py'} if prefix == 'motomind_milly/' else set()
    if prefix == 'motomind_milly/':
        allowed.update(name+'.py' for name in launchers)
    sources = {n[len(prefix):] for n in names if n.startswith(prefix) and n.endswith('.py')}
    assert sources == allowed, f'implementation source leaked or facade missing: {sources}'
    assert not any(n.endswith(('.c', '.cpp', '.h', '.hpp', '.a', '.pyc', '.pyx',
                              '.lib', '.obj', '.exp', '.pdb')) for n in names), 'build source/artifact leaked'
    modules = ('_core', '_sdk', 'gravity_comp', '_motion_gravity', 'mode_supervisor', 'motion', 'profile',
               '_worker_rpc', *('_compiled_'+n for n in launchers)) if prefix == 'motomind_milly/' else ('__init__', 'calibration')
    for name in (*modules, *extra_modules):
        for extension in extensions:
            if extension == '.so':
                present = any(n.startswith(prefix+name+'.') and n.endswith(extension) for n in names)
            else:
                present = prefix+name+extension in names
            assert present, f'missing compiled module: {name} ({extension})'


def verify_windows_tags(archive, info):
    header = next(name for name in archive.namelist() if name.endswith('.dist-info/WHEEL'))
    metadata = BytesParser().parsebytes(archive.read(header))
    # Compressed wheel tags expand to a Cartesian product. Each supported CPython
    # runtime picks the pair matching its own interpreter and ABI.
    expected = {f'{interpreter}-{abi}-win_amd64'
                for interpreter in WINDOWS_ABIS for abi in WINDOWS_ABIS}
    assert set(metadata.get_all('Tag', [])) == expected, 'Windows wheel tags differ from supported Python versions'
    requires_python = {part.strip() for part in info.get('Requires-Python', '').split(',')}
    assert requires_python == set(WINDOWS_PYTHON.split(',')), (
        'Windows wheel Python bounds differ from supported Python versions')


def verify_unix_tags(archive, platform, extensions, label):
    headers = [name for name in archive.namelist() if name.endswith('.dist-info/WHEEL')]
    assert len(headers) == 1, f'expected one {label} WHEEL metadata entry'
    metadata = BytesParser().parsebytes(archive.read(headers[0]))
    expected = {f'{interpreter}-{abi}-{platform}' for interpreter in UNIX_ABIS for abi in UNIX_ABIS}
    tags = metadata.get_all('Tag', [])
    assert len(tags) == len(expected) and set(tags) == expected, (
        f'{label} wheel tags differ from supported Python versions')
    assert all(name.endswith(extensions) for name in archive.namelist() if name.endswith('.so')), (
        f'{label} wheel contains an extension with an unexpected ABI suffix')
    return metadata


def verify_linux_arm64(archive):
    metadata = verify_unix_tags(archive, LINUX_ARM64_PLATFORM, LINUX_ARM64_EXTENSIONS, 'Linux ARM64')
    assert metadata['Root-Is-Purelib'] == 'false', 'Linux ARM64 wheel requires a native installation'
    names = archive.namelist()
    assert len(names) == len(set(names)), 'duplicate paths in Linux ARM64 wheel'
    native = {name for name in names
              if name.endswith(('.so', '.pyd', '.dll', '.dylib')) or '.so.' in Path(name).name}
    assert all(name.endswith(LINUX_ARM64_EXTENSIONS) for name in native), (
        'Linux ARM64 wheel contains an extension with an unexpected ABI suffix')
    modules = [{name.removesuffix(extension) for name in native if name.endswith(extension)}
               for extension in LINUX_ARM64_EXTENSIONS]
    assert modules[0] and all(group == modules[0] for group in modules), (
        'Linux ARM64 wheel extension modules differ across CPython ABIs')
    for name in sorted(native):
        with archive.open(name) as stream:
            header = stream.read(64)
        assert (len(header) == 64 and header.startswith(ELF64_LE)
                and struct.unpack_from('<HHI', header, 16) == (ET_DYN, EM_AARCH64, 1)), (
                    f'Linux ARM64 wheel requires a 64-bit AArch64 ELF shared object: {name}')


def inspect_windows_requirements(root, artifacts):
    folder = root/'dist/windows_x86_64'
    wheels = sorted(folder.glob('pin-*.whl'))
    assert len(wheels) == 1, 'expected one Windows Pinocchio wheel'
    pin = wheels[0]
    with ZipFile(pin) as archive:
        names = archive.namelist()
        verify_no_tracking_paths(names)
        meta = next(n for n in names if n.endswith('.dist-info/METADATA'))
        info = BytesParser().parsebytes(archive.read(meta))
        assert info['Name'].lower() == 'pin'
        assert pin.name == f'pin-{info["Version"]}-{WINDOWS_WHEEL_TAG}.whl'
        verify_windows_tags(archive, info)
        for extension in WINDOWS_EXTENSIONS:
            assert 'pinocchio/pinocchio_pywrap_default'+extension in names, (
                f'missing Windows Pinocchio binding: {extension}')
    path = pin.relative_to(root).as_posix()
    artifacts[path] = sha(pin.read_bytes())
    required = {name for name in artifacts if name.startswith('dist/windows_x86_64/')}
    assert {p.relative_to(root).as_posix() for p in folder.rglob('*.whl')} == required, (
        'unexpected extra Windows wheel in bundle')
    check_wheels(root/name for name in required)
    lines = (root/'requirements-windows.txt').read_text(encoding='utf-8').splitlines()
    paths = [line.strip().removeprefix('./') for line in lines if line.strip() and not line.lstrip().startswith('#')]
    assert len(paths) == len(required) and set(paths) == required, 'Windows installer wheel list differs from bundle'


def inspect(root, version):
    assert re.fullmatch(r'\d+\.\d+\.\d+', version)
    release_version = tuple(map(int, version.split('.')))
    notes = root/'RELEASE_NOTES.md'
    if notes.exists():
        assert notes.read_text(encoding='utf-8').splitlines()[:1] == [f'# Milly SDK {version}'], 'release notes version differs from SDK'
    assert not (root/'ros/tests').exists(), 'development/CI tests must live under .github/tests/ros'
    assert not (root/'examples/ros').exists(), 'ROS examples are development-only'
    assert not (root/'ros/README.md').exists(), 'ROS documentation belongs in SDK_ROS2_guide.md'
    for name in ('test_examples.py', 'test_example_launch.py'):
        assert not (root/'.github/tests/ros'/name).exists(), 'development example tests must not be exported'
    tools = root/'tests/tools'
    assert not tools.exists() and not tools.is_symlink(), 'development-only tests/tools in release'
    verify_no_tracking_tree(root)
    artifacts, versions, models = {}, set(), set()
    profile_hashes = set()
    urdf = (root / 'milly_description/urdf/MILLY.urdf').read_bytes()
    model = json.loads((root / 'milly_description/model_manifest.json').read_text())
    assert model['sdk_urdf_sha256'] == sha(urdf), 'description URDF hash mismatch'
    for name, digest in model['mesh_sha256'].items():
        path = root / 'milly_description/meshes' / name
        data = path.read_bytes()
        assert not data.startswith(b'version https://git-lfs.github.com/spec/v1'), (
            f'Git LFS model data is missing: {name}. In the release checkout, run '
            'git lfs install && git lfs pull, then retry. '
            'For an archive, use the complete bundle from GitHub Releases.')
        assert sha(data) == digest, f'mesh mismatch: {name}'
    for mesh in ET.fromstring(urdf).iter('mesh'):
        uri = mesh.attrib['filename']
        assert uri.startswith('package://milly_description/'), uri
        assert (root / 'milly_description' / uri.removeprefix('package://milly_description/')).is_file(), uri
    calibration_hashes = set()
    profiles = {'MILLY_DEFAULT.yaml', 'MILLY_SAMPLE.yaml', 'milly_canonical.yaml', 'milly_cal.yaml'}
    linux = root/'dist/linux_x86_64'
    if release_version >= (1, 3, 0):
        targets = [(linux, LINUX_WHEEL_TAG, LINUX_EXTENSIONS)]
    else:
        targets = [(linux/f'python3.{minor}', f'cp3{minor}-cp3{minor}-linux_x86_64', ('.so',))
                   for minor in range(10, 13)]
    linux_arm64 = root/'dist/linux_aarch64'
    windows = root/'dist/windows_x86_64'
    macos = root/'dist/macos_arm64'
    if release_version >= (1, 4, 0):
        for folder in (linux_arm64, windows, macos, root/'dist/teaching'):
            assert folder.is_dir(), f'required release wheel directory is missing: {folder}'
    if linux_arm64.exists():
        targets.append((linux_arm64, LINUX_ARM64_WHEEL_TAG, LINUX_ARM64_EXTENSIONS))
    if windows.exists():
        targets.append((windows, WINDOWS_WHEEL_TAG, WINDOWS_EXTENSIONS))
    if macos.exists():
        targets.append((macos, MACOS_WHEEL_TAG, MACOS_EXTENSIONS))
    for folder, tag, extensions in targets:
        sdks = list(folder.glob(f'motomind_milly_sdk-{version}-*.whl'))
        rms = list(folder.glob(f'motomind_robot_model-*-{tag}.whl'))
        assert len(sdks) == len(rms) == 1, f'expected one wheel of each package: {folder}'
        if folder == linux_arm64:
            assert set(folder.rglob('*.whl')) == {sdks[0], rms[0]}, (
                'expected exactly two Linux ARM64 release wheels')
        for wheel in (sdks[0], rms[0]):
            artifacts[wheel.relative_to(root).as_posix()] = sha(wheel.read_bytes())
            with ZipFile(wheel) as z:
                metadata = [n for n in z.namelist() if n.endswith('.dist-info/METADATA')]
                assert len(metadata) == 1
                info = BytesParser().parsebytes(z.read(metadata[0]))
                assert wheel.name.endswith(f'-{tag}.whl'), wheel.name
                if folder == windows:
                    verify_windows_tags(z, info)
                if folder == linux:
                    verify_unix_tags(z, 'linux_x86_64', LINUX_EXTENSIONS, 'Linux')
                if folder == linux_arm64:
                    package = info['Name'].replace('-', '_')
                    assert wheel.name == f'{package}-{info["Version"]}-{tag}.whl', wheel.name
                    verify_linux_arm64(z)
                if folder == macos:
                    verify_unix_tags(z, 'macosx_14_0_arm64', MACOS_EXTENSIONS, 'macOS')
                if wheel == rms[0]:
                    assert info['Name'] == 'motomind-robot-model'
                    models.add(info['Version'])
                    verify_compiled_wheel(set(z.namelist()), 'motomind_robot_model/', extensions)
                    continue
                assert info['Name'] == 'motomind-milly-sdk'
                versions.add(info['Version'])
                prefix = 'motomind_milly/'
                names = set(z.namelist())
                assert prefix + 'button.py' not in names, 'development button module leaked'
                extra_modules = ('_diagnostics', '_logging', 'gsusb_transport', '_verified_gsusb',
                                 '_windows_log_lock') if folder == linux_arm64 else ()
                verify_compiled_wheel(names, prefix, extensions, extra_modules)
                if folder == macos:
                    assert all(prefix+'_verified_gsusb'+extension in names for extension in extensions), (
                        'missing compiled macOS gs_usb verification module')
                    assert any(n.startswith(prefix+'.dylibs/libusb-') and n.endswith('.dylib') for n in names), (
                        'missing bundled macOS libusb library')
                found = {Path(n).name for n in names if n.startswith(prefix+'profiles/') and n.endswith('.yaml')}
                assert found == profiles, f'profile allowlist violation: {found}'
                profile_hashes.add(tuple((n, sha(z.read(prefix+'profiles/'+n))) for n in sorted(profiles)))
                assert z.read(prefix+'robot/MILLY.urdf') == urdf, 'wheel/release URDF mismatch'
                data = z.read(prefix+'profiles/milly_cal.yaml')
                calibration_hashes.add(sha(data))
                cal = yaml.safe_load(data)
                assert cal['model_compatibility'] == {'status': 'validated', 'coordinates': 'motor_raw', 'urdf_sha256': sha(urdf)}
                assert cal['use_calibrated_params'] is True
                assert cal['provenance']['operator_accepted'] is True
                assert all(p['mass'] > 0 for p in cal['inertia_params'].values())
    assert versions == {version}, 'SDK metadata version differs from requested release'
    assert len(models) == 1, 'robot model versions differ across platforms'
    assert len(profile_hashes) == len(calibration_hashes) == 1, 'wheel profile or calibration differs across platforms'
    if windows.exists():
        inspect_windows_requirements(root, artifacts)
    teaching = inspect_teaching(root)
    if teaching:
        wheel, _ = teaching
        artifacts[wheel.relative_to(root).as_posix()] = sha(wheel.read_bytes())
    packages = {}
    for path in sorted((root/'ros/src').glob('*/package.xml')):
        doc = ET.parse(path)
        packages[doc.findtext('name')] = doc.findtext('version')
    assert set(packages) == {'milly_sdk_interfaces', 'milly_sdk_ros', 'milly_sdk_description', 'milly_sdk_bringup'}
    result = {'sdk_version': version, 'robot_model_version': models.pop(), 'ros_packages': packages,
            'urdf_sha256': sha(urdf), 'calibration_sha256': calibration_hashes.pop(),
            'profile_sha256': dict(profile_hashes.pop()), 'wheels': artifacts}
    if teaching:
        result['teaching_sdk_version'] = teaching[1]
    return result


def inspect_teaching(root):
    """Keep the optional pure-Python teaching package independent of Milly/ROS."""
    folder = root/'dist/teaching'
    required = (root/'examples/python/milly_teleop.py').exists()
    if not folder.exists():
        assert not required, 'teaching examples require the independent teaching wheel'
        return None  # older release bundles have no teaching component
    wheels = list(folder.glob('*.whl'))
    assert len(wheels) == 1, 'expected one teaching wheel'
    wheel = wheels[0]
    assert not wheel.is_symlink(), 'symlinked teaching wheel'
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        verify_no_tracking_paths(names)
        metas = [n for n in names if n.endswith('.dist-info/METADATA')]
        assert len(metas) == 1, 'teaching wheel metadata missing'
        info = BytesParser().parsebytes(archive.read(metas[0]))
        assert info['Name'] == 'motomind-teaching-sdk', 'unexpected teaching package'
        assert re.fullmatch(r'\d+\.\d+\.\d+', info['Version']), 'invalid teaching version'
        assert wheel.name == f'motomind_teaching_sdk-{info["Version"]}-py3-none-any.whl', 'teaching wheel must be portable'
        headers = [n for n in names if n.endswith('.dist-info/WHEEL')]
        assert len(headers) == 1 and b'Tag: py3-none-any' in archive.read(headers[0]), 'invalid teaching wheel tag'
        assert {'motomind_teaching/device.py', 'motomind_teaching/feedback.py'} <= set(names), 'teaching API missing'
        assert not any(n.startswith(('motomind_milly/', 'milly_sdk_ros/')) for n in names), 'teaching package couples to Milly/ROS'
        assert not any(re.search(r'(?i)milly|robot.learning|rclpy', d) for d in info.get_all('Requires-Dist', [])), 'teaching dependencies couple to robot control'
    return wheel, info['Version']


def verify_inventory(root, inventory):
    assert inventory, 'empty release inventory'
    verify_no_tracking_paths(inventory)
    for name, digest in inventory.items():
        path = root/name
        assert not Path(name).is_absolute() and '..' not in Path(name).parts, name
        assert path.resolve().is_relative_to(root.resolve()), name
        assert not path.is_symlink(), f'symlinked release file: {name}'
        assert sha(path.read_bytes()) == digest, f'release file hash mismatch: {name}'


def verify_manifest(root, saved):
    result = inspect(root, saved['sdk_version'])
    assert not any(Path(name).parts[0] == 'logs' for name in saved['files']), 'runtime logs in release inventory'
    assert not any(Path(name).name in LOCAL_ONLY_NAMES for name in saved['files']), 'local-only marker in release inventory'
    extra_wheels = {name for name in saved['files'] if name.endswith('.whl')} - result['wheels'].keys()
    assert not extra_wheels, f'unverified wheels in release inventory: {sorted(extra_wheels)}'
    verify_inventory(root, saved['files'])
    guide_prefix = 'docs/' if tuple(map(int, saved['sdk_version'].split('.'))) >= (1, 3, 0) else ''
    linux_install = guide_prefix + 'INSTALL_LINUX_AMD64.md'
    if not guide_prefix and not (root/linux_install).is_file():
        linux_install = 'INSTALL.md'
    required = {
        *result['wheels'], 'LICENSE', linux_install, 'README.md', 'RELEASE_NOTES.md', 'CHANGELOG.md',
        'SUMMARY.md', '.gitbook.yaml',
        *(f'docs/{name}.md' for name in ('examples', 'python_examples', 'profiles', 'milly_model')),
        'scripts/set_can_interface.sh', 'milly_description/model_manifest.json',
        'milly_description/urdf/MILLY.urdf',
        guide_prefix + 'SDK_python_guide.md', guide_prefix + 'SDK_ROS2_guide.md',
        *(f'ros/src/{name}/package.xml' for name in result['ros_packages']),
        'scripts/setup_ros_humble.sh', 'scripts/ros_env.sh', 'scripts/check_ros_install.py',
        'scripts/setup_teaching_usb.sh', 'scripts/clean_ros_metadata.py',
        *(f'.github/tests/ros/{name}' for name in (
            'test_backend.py', 'test_ros_node.py', 'test_motor_gui.py',
            'test_position_monitor.py', 'test_rviz_config.py', 'test_launch_layout.py',
            'test_install_metadata.py', 'test_teaching_preview.py', 'test_ros_environment.py')),
        *(f'scripts/ci/{name}.py' for name in ('verify_release', 'install_wheels', 'smoke_wheel',
                                             'package_release', 'test_readme_examples', 'test_mujoco_model',
                                             'wheel_matrix')),
        '.github/workflows/release-ci.yml', '.github/workflows/release-publish.yml',
    }
    if (root/'dist/windows_x86_64').exists():
        required.update({guide_prefix + 'INSTALL_WINDOWS.md', 'requirements-windows.txt',
                         'scripts/ci/windows_runtime.py', 'scripts/ci/check_windows_clean.py'})
    if (root/'dist/macos_arm64').exists():
        required.add(guide_prefix + 'INSTALL_MACOS.md')
    if (root/'dist/linux_aarch64').exists():
        required.update({'docs/INSTALL_LINUX_ARM64.md', 'scripts/list_can_interfaces.py',
                         'scripts/setup_gs_usb.sh', 'scripts/ci/test_gs_usb.py',
                         'scripts/ci/check_linux_can.py',
                         'scripts/ci/run_linux_can.sh', 'scripts/ci/virtual_robot.py',
                         'scripts/ci/virtual_feedback.py'})
    if tuple(map(int, saved['sdk_version'].split('.'))) >= (1, 4, 0):
        required.update(f'scripts/ci/{name}' for name in (
            'test_teaching_port.py', 'virtual_teaching.py', 'run_clean_install.sh',
            'check_ros_bringup.py', 'run_ros_bringup.sh'))
    if guide_prefix:
        required.update({
            'scripts/setup_ros_jazzy.sh', 'scripts/setup_ros_linux.sh',
            'scripts/ci/check_user_install.py', 'scripts/ci/test_python_guide.py',
            'scripts/ci/documented_cli.py',
            '.github/tests/ros/test_ros_guide_cli.py',
        })
    # A hash list alone must not let omitted ROS/runtime/docs files pass packaging.
    for folder in ('ros/src', '.github/tests/ros', 'examples/python', 'milly_description'):
        required.update(p.relative_to(root).as_posix() for p in (root/folder).rglob('*')
            if p.is_file() and not ({'__pycache__', '.pytest_cache'} & set(p.parts))
            and p.suffix != '.pyc' and p.name not in LOCAL_ONLY_NAMES)
    assert required <= saved['files'].keys(), f'missing inventory entries: {sorted(required - saved["files"].keys())}'
    assert {k:v for k,v in saved.items() if k != 'files'} == result, 'manifest differs from bundle'
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument('--write-manifest', action='store_true')
    p.add_argument('--version', help='required when generating the manifest')
    a = p.parse_args()
    manifest = a.root/'.github/release_manifest.json'
    legacy_manifest = a.root/'release_manifest.json'
    expected = a.version if a.write_manifest else json.loads(manifest.read_text())['sdk_version']
    if not expected or not re.fullmatch(r'\d+\.\d+\.\d+', expected):
        p.error('a MAJOR.MINOR.PATCH version is required')
    if a.write_manifest:
        result = inspect(a.root, expected)
        excluded = LOCAL_BUILD_DIRS
        result['files'] = {p.relative_to(a.root).as_posix(): sha(p.read_bytes())
            for p in sorted(a.root.rglob('*')) if p.is_file() and p not in (manifest, legacy_manifest)
            and not (set(p.relative_to(a.root).parts) & excluded)
            and (p.suffix != '.whl' or p.relative_to(a.root).as_posix() in result['wheels'])
            and p.suffix != '.pyc' and p.name not in LOCAL_ONLY_NAMES}
        verify_manifest(a.root, result)
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
        legacy_manifest.unlink(missing_ok=True)
    else:
        saved = json.loads(manifest.read_text())
        result = verify_manifest(a.root, saved)
    pairs = sum(Path(name).name.startswith('motomind_milly_sdk-') for name in result['wheels'])
    print(f"Release {result['sdk_version']}: all {pairs} wheel pairs, profiles, calibration and meshes verified")


if __name__ == '__main__':
    main()
