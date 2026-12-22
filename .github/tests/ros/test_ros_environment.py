"""Exercise the public ROS shell scripts in disposable bundles without ROS or hardware."""
from pathlib import Path
import os
import subprocess

import pytest


SDK = next(p for p in Path(__file__).resolve().parents
           if (p/'scripts/ros_env.sh').is_file())


@pytest.fixture(params=[('humble', '22.04', 'x86_64'), ('humble', '22.04', 'aarch64'),
                        ('jazzy', '24.04', 'x86_64')],
                ids=['humble-x86_64', 'humble-arm64', 'jazzy-x86_64'])
def distribution(request):
    return request.param


@pytest.fixture
def bundle(tmp_path, distribution):
    distro, ubuntu, machine = distribution
    root = tmp_path/'release with spaces'
    scripts = root/'scripts'
    scripts.mkdir(parents=True)
    underlay = tmp_path/distro
    underlay.mkdir()
    os_release = tmp_path/'os-release'
    os_release.write_text(f'ID=ubuntu\nVERSION_ID={ubuntu}\n')
    # ROS setup scripts read optional variables without nounset guards.
    (underlay/'setup.bash').write_text(
        f': "$AMENT_TRACE_SETUP_FILES"\nexport MILLY_TEST_ROS=loaded ROS_DISTRO={distro}\n')
    script = scripts/'ros_env.sh'
    script.write_text((SDK/'scripts/ros_env.sh').read_text()
                      .replace('/etc/os-release', str(os_release))
                      .replace('/opt/ros/$distro', str(underlay)))
    system_bin = root/'system-bin'
    system_bin.mkdir()
    system_python = system_bin/'python3'
    system_python.write_text('#!/bin/sh\nexit 0\n')
    system_python.chmod(0o755)
    uname = system_bin/'uname'
    uname.write_text(f'#!/bin/sh\necho {machine}\n')
    uname.chmod(0o755)
    install = root/'install/ros-native'
    install.mkdir(parents=True)
    (install/'local_setup.bash').write_text(': "$COLCON_TRACE"\nexport MILLY_TEST_OVERLAY=loaded\n')
    return root, script, underlay


@pytest.fixture
def setup(bundle, distribution):
    root, script, underlay = bundle
    scripts = script.parent
    distro = distribution[0]
    setup_file = scripts/f'setup_ros_{distro}.sh'
    setup_file.write_bytes((SDK/'scripts'/setup_file.name).read_bytes())
    (scripts/'setup_ros_linux.sh').write_text((SDK/'scripts/setup_ros_linux.sh').read_text()
        .replace('/etc/os-release', str(underlay.parent/'os-release'))
        .replace('/opt/ros/$DISTRO/setup.bash', str(underlay/'setup.bash'))
        .replace('PYTHON=/usr/bin/python3', f'PYTHON="{root}/system-bin/python3"'))
    package = root/'ros/src/milly_sdk_ros/package.xml'
    package.parent.mkdir(parents=True)
    package.touch()
    for name in ('sudo', 'apt-get'):
        executable = root/'system-bin'/name
        executable.write_text('#!/bin/sh\nexit 93\n')
        executable.chmod(0o755)
    return setup_file


def shell(script, commands):
    env = dict(os.environ)
    for name in ('ROS_DISTRO', 'AMENT_TRACE_SETUP_FILES', 'COLCON_TRACE', 'VIRTUAL_ENV', 'CONDA_PREFIX'):
        env.pop(name, None)
    env['PATH'] = str(script.parents[1]/'system-bin') + os.pathsep + env['PATH']
    return subprocess.run(['bash', '--noprofile', '--norc', '-c', commands, '_', str(script)],
                          env=env, text=True, capture_output=True, timeout=10)


def test_public_setup_dry_run_installs_to_user_site_and_builds_ros(setup, distribution):
    result = shell(setup, 'bash "$1" --dry-run')
    assert result.returncode == 0, result.stderr
    assert f'ros-{distribution[0]}-rviz2' in result.stdout
    assert 'install_wheels.py --user' in result.stdout
    assert 'colcon' in result.stdout
    assert ('PIP_BREAK_SYSTEM_PACKAGES=1' in result.stdout) == (distribution[0] == 'jazzy')


@pytest.mark.parametrize('distribution', [('humble', '22.04', 'aarch64')], indirect=True)
@pytest.mark.parametrize(('rviz_status', 'audit', 'expected_exit', 'expect_apt'), [
    ('ii ', 'L4T package is unconfigured', 0, False),
    ('iU ', '', 0, True),
    ('iU ', 'L4T package is unconfigured', 1, False),
])
def test_arm64_setup_handles_existing_packages_and_dpkg_audit(setup, rviz_status, audit,
                                                            expected_exit, expect_apt):
    system_bin = setup.parents[1]/'system-bin'
    apt_log = system_bin/'apt.log'
    commands = {
        'dpkg-query': f'if [ "$3" = ros-humble-rviz2 ]; then printf "%s" "{rviz_status}"; else printf "ii "; fi',
        'dpkg': f'printf "%s" "{audit}"',
        'sudo': 'exit 93' if rviz_status == 'ii ' else 'exec "$@"',
        'apt-get': 'echo "$*" >> "${0%/*}/apt.log"',
    }
    for name, command in commands.items():
        executable = system_bin/name
        executable.write_text(f'#!/bin/sh\n{command}\n')
        executable.chmod(0o755)

    result = shell(setup, 'bash "$1"')
    assert result.returncode == expected_exit, result.stderr
    assert apt_log.exists() == expect_apt
    if expect_apt:
        update, install = apt_log.read_text().splitlines()
        assert update == 'update'
        assert install.startswith('install -y ')
        assert 'ros-humble-rviz2' in install
    if expected_exit == 0:
        assert 'Installation verified (no CAN)' in result.stdout
    else:
        assert 'dpkg --audit' in result.stderr
        assert audit in result.stderr


def test_setup_rejects_active_virtual_environment(setup):
    result = shell(setup, 'export VIRTUAL_ENV=/tmp/venv; bash "$1" --dry-run')
    assert result.returncode == 1
    assert 'without an active virtual environment' in result.stderr
    assert '[dry-run]' not in result.stdout


@pytest.mark.parametrize('distribution', [('jazzy', '24.04', 'aarch64')], indirect=True)
def test_jazzy_on_arm64_rejected_before_setup_or_activation(setup, bundle):
    _, environment, _ = bundle
    for script, commands in ((setup, 'bash "$1" --dry-run'), (environment, 'source "$1"')):
        result = shell(script, commands)
        assert result.returncode == 1
        assert 'requires x86_64' in result.stderr
        assert not result.stdout


@pytest.mark.parametrize('strict', [False, True])
def test_source_accepts_optional_unset_ros_variables_and_preserves_shell_options(bundle, distribution, strict):
    _, script, _ = bundle
    commands = ('set -euo pipefail\n' if strict else 'set -e\n') + '''
export PYTHONNOUSERSITE=1
source "$1"
source "$1"
[[ "$MILLY_TEST_ROS" == loaded && "$MILLY_TEST_OVERLAY" == loaded ]]
[[ "$MOTOMIND_CONFIG_DIR" == "${1%/scripts/ros_env.sh}/profiles" ]]
[[ -z "${PYTHONNOUSERSITE:-}${VIRTUAL_ENV:-}" ]]
'''
    commands += '[[ $- == *u* ]]' if strict else '[[ $- != *u* ]]'
    result = shell(script, commands)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count('environment ready') == 2
    assert f'ROS 2 {distribution[0]} environment ready' in result.stdout


def test_environment_ignores_the_old_install_layout(bundle):
    root, script, _ = bundle
    (root/'install/local_setup.bash').write_text('return 23\n')
    result = shell(script, 'set -euo pipefail; source "$1"; [[ "$MILLY_TEST_OVERLAY" == loaded ]]')
    assert result.returncode == 0, result.stderr
    (root/'install/ros-native/local_setup.bash').unlink()
    result = shell(script, 'source "$1"')
    assert result.returncode == 1
    assert 'Milly ROS build is missing' in result.stderr


def test_removed_setup_option_has_an_actionable_error(bundle):
    _, script, _ = bundle
    result = shell(script, 'source "$1" --venv')
    assert result.returncode == 2
    assert 'Use: source scripts/ros_env.sh' in result.stderr


@pytest.mark.parametrize('stage', ['underlay', 'overlay'])
@pytest.mark.parametrize('strict', [False, True])
def test_source_failure_propagates_and_restores_nounset(bundle, stage, strict):
    root, script, underlay = bundle
    path = {'underlay': underlay/'setup.bash',
            'overlay': root/'install/ros-native/local_setup.bash'}[stage]
    path.write_text('return 23\n')
    commands = ('set -u\n' if strict else '') + '''
if source "$1"; then exit 90; else result=$?; fi
[[ $result -eq 23 ]]
'''
    commands += '[[ $- == *u* ]]' if strict else '[[ $- != *u* ]]'
    result = shell(script, commands)
    assert result.returncode == 0, result.stderr
    assert 'environment ready' not in result.stdout


def test_other_ros_distribution_rejected_before_activation(bundle):
    _, script, _ = bundle
    result = shell(script, 'export ROS_DISTRO=rolling; source "$1"')
    assert result.returncode == 1
    assert 'fresh terminal' in result.stderr
    assert 'environment ready' not in result.stdout


@pytest.mark.parametrize('missing, message', [
    ('underlay', 'ROS 2 {distro} is missing'),
    ('overlay', 'Milly ROS build is missing'),
])
def test_incomplete_install_has_an_actionable_error(bundle, distribution, missing, message):
    root, script, underlay = bundle
    path = {'underlay': underlay/'setup.bash',
            'overlay': root/'install/ros-native/local_setup.bash'}[missing]
    path.unlink()
    result = shell(script, 'set -eu; source "$1"')
    assert result.returncode == 1
    assert message.format(distro=distribution[0]) in result.stderr
    assert 'environment ready' not in result.stdout


def test_script_must_be_sourced(bundle):
    _, script, _ = bundle
    result = subprocess.run(['bash', str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert 'Use: source scripts/ros_env.sh' in result.stderr


def test_non_bash_shell_has_an_actionable_error(bundle):
    _, script, _ = bundle
    env = {name: value for name, value in os.environ.items() if name != 'BASH_VERSION'}
    result = subprocess.run(['dash', '-c', '. "$1"', '_', str(script)],
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert 'Open Bash first' in result.stderr
