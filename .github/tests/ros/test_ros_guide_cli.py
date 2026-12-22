"""Exercise the public ROS guide commands against a fake arm and installed packages."""
from collections import defaultdict
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import time
from urllib.parse import unquote, urlparse
import xml.etree.ElementTree as ET

import pytest
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import String

from test_ros_node import runtime, wait_for  # reuse the fake-driver DDS fixture


SDK = next(path for path in Path(__file__).resolve().parents if (path / 'ros/src').is_dir())
GUIDE = next(path for path in (SDK / 'docs/SDK_ROS2_guide.md', SDK / 'SDK_ROS2_guide.md')
             if path.is_file())


def guide_commands():
    text = GUIDE.read_text(encoding='utf-8')
    rows = re.findall(r'`(ros2 [^`\n]+)`', text)
    for block in re.findall(r'```bash\n(.*?)```', text, flags=re.DOTALL):
        rows.extend(line for line in block.replace('\\\n', '').splitlines()
                    if line.lstrip().startswith('ros2 '))
    return [shlex.split(row.replace('MILLY_ABCD', 'MILLY_TEST'))
            for row in dict.fromkeys(rows)]


def cli(command, **kwargs):
    result = subprocess.run(command, cwd=SDK, text=True, capture_output=True, timeout=20, **kwargs)
    assert result.returncode == 0, f'{shlex.join(command)}\n{result.stdout}\n{result.stderr}'
    return result.stdout


def rviz_window(pid):
    # RViz can remove its splash window while XQueryTree enumerates children.
    command = ['xdotool', 'search', '--all', '--onlyvisible', '--pid', pid, '--name', 'RViz']
    deadline = time.monotonic() + 20
    while True:
        result = subprocess.run(command, text=True, capture_output=True, timeout=3)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.splitlines()[0]
        disappearing = 'BadWindow' in result.stderr and 'X_QueryTree' in result.stderr
        if result.returncode != 1 or (result.stderr.strip() and not disappearing):
            pytest.fail(f'{shlex.join(command)} failed: {result.stderr}')
        if time.monotonic() >= deadline:
            pytest.fail(f'No visible RViz window for PID {pid}: {result.stderr}')
        time.sleep(0.1)


def test_rviz_search_rechecks_only_transient_window_errors(monkeypatch):
    responses = iter([subprocess.CompletedProcess([], 1, '', 'BadWindow (X_QueryTree)'),
                      subprocess.CompletedProcess([], 1, '', ''),
                      subprocess.CompletedProcess([], 0, '123\n', ''),
                      subprocess.CompletedProcess([], 1, '', 'Cannot open display')])
    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs: next(responses))
    assert rviz_window('77') == '123'
    with pytest.raises(pytest.fail.Exception, match='Cannot open display'):
        rviz_window('77')


def test_documented_services_topics_and_introspection(runtime, tmp_path, monkeypatch):
    _, _, _, arm, _ = runtime
    for row in arm.rows:
        row.feedback_age_s = 0.01
    services = defaultdict(list)
    graph_commands = []
    rates = []
    commands = guide_commands()
    for command in commands:
        if command[1:3] == ['service', 'call']:
            assert command[3].startswith('/milly/MILLY_TEST/')
            services[command[3].rsplit('/', 1)[-1]].append(command)
        elif command[1:3] == ['topic', 'hz']:
            rates.append(command)
        elif (command[1:3] in (['interface', 'show'], ['topic', 'list'], ['service', 'list'],
                               ['action', 'list'], ['param', 'get'])
              or (command[1:3] == ['topic', 'echo'] and '--once' in command
                  and command[3].startswith('/milly/MILLY_TEST/'))):
            graph_commands.append(command)

    def call(name):
        for command in services[name]:
            assert 'success=True' in cli(command), shlex.join(command)

    stages = (
        ('get_robot_info', 'set_gains', 'enable', 'hold_mode', 'move_j', 'move_p',
         'gripper', 'fk', 'set_max_vel'),
        ('float_mode', 'emergency_stop', 'recover', 'enable', 'disable', 'enable', 'shutdown'),
    )
    assert set(services) == {name for stage in stages for name in stage}
    for name in stages[0]:
        call(name)
    for command in graph_commands:
        output = cli(command)
        if command[1:3] == ['param', 'get']:
            assert 'Double value is: 30.0' in output

    mit, = [command for command in commands if command[1:3] == ['topic', 'pub']]
    assert mit[3:5] == ['--once', '/milly/MILLY_TEST/move_mit']
    cli(mit)
    wait_for(lambda: any(name == 'move_mit' for name, _ in arm.calls))
    rate, = rates
    rate_log = tmp_path / 'motor-state-rate.log'
    monkeypatch.setenv('PYTHONUNBUFFERED', '1')
    with running_command(rate, rate_log):
        try:
            wait_for(lambda: 'average rate:' in rate_log.read_text(), timeout=12)
        except AssertionError:
            pytest.fail(rate_log.read_text())

    for name in stages[1]:
        call(name)


def test_documented_hardware_launch_and_discovery_arguments():
    commands = guide_commands()
    discovery, = [command for command in commands if command[1:4] == ['run', 'milly_sdk_ros', 'discover']]
    assert '--interface' in cli([*discovery, '--help'])
    launches = [command for command in commands if command[1] == 'launch']
    assert len({command[3] for command in launches}) == 4
    for command in launches:
        # Resolve installed launch declarations without ever starting a hardware node.
        output = cli([*command[:4], '--show-args'])
        for binding in command[4:]:
            name, _, _ = binding.partition(':=')
            assert f"'{name}'" in output, output


@contextmanager
def running_command(command, log_path):
    with log_path.open('w') as log:
        launch = subprocess.Popen(command, cwd=SDK, stdout=log, stderr=subprocess.STDOUT,
                                  start_new_session=True)
        try:
            yield launch
        finally:
            if launch.poll() is None:
                launch.send_signal(signal.SIGINT)
                try:
                    launch.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(launch.pid, signal.SIGKILL)
                    launch.wait(timeout=5)


def test_headless_teaching_preview_with_documented_profile(tmp_path):
    if not (SDK / 'dist/teaching').is_dir():
        pytest.skip('the documented teaching configuration is installed in the release bundle')
    preview, = [command for command in guide_commands() if command[1:4] == [
        'launch', 'milly_sdk_description', 'teaching_preview.launch.py']]
    # Reuse the public profile only. Never pass the documented serial port to CI.
    profile, = [arg for arg in preview[4:] if arg.startswith('profile:=')]
    launch = [*preview[:4], profile.replace('$PWD', str(SDK)), 'fake:=true', 'gui:=false']
    status = ['ros2', 'topic', 'echo', '/milly/teaching_preview/status', 'std_msgs/msg/String',
              '--once', '--qos-durability', 'transient_local']
    log = tmp_path / 'teaching-preview.log'
    with running_command(launch, log) as process:
        output = cli(status)
        if 'WAITING FOR INPUT' in output:
            output = cli(status)
        assert 'FAKE: LIVE' in output
        assert process.poll() is None, log.read_text()
    assert process.returncode == 0, log.read_text()


def test_documented_display_consumes_fake_driver_feedback(runtime, tmp_path):
    _, client, _, arm, _ = runtime
    for row in arm.rows:
        row.feedback_age_s = 0.01
    launch, = [command for command in guide_commands() if command[1:4] == [
        'launch', 'milly_sdk_description', 'display.launch.py']]
    rviz = bool(os.environ.get('DISPLAY'))
    if not rviz:
        launch.append('gui:=false')
    topic = '/milly/MILLY_TEST/robot_description'
    descriptions = []
    client.create_subscription(String, topic, descriptions.append,
                               QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    tf_command = ['ros2', 'topic', 'echo', '/milly/MILLY_TEST/tf', 'tf2_msgs/msg/TFMessage', '--once']
    log = tmp_path / 'display.log'
    with running_command(launch, log) as process:
        tf = cli(tf_command)
        assert 'MILLY_TEST/finger_1' in tf and 'MILLY_TEST/finger_2' in tf
        wait_for(lambda: descriptions)
        robot = ET.fromstring(descriptions[0].data)
        visuals = robot.findall('.//visual[geometry]')
        meshes = [urlparse(visual.find('geometry/mesh').get('filename')) for visual in visuals]
        assert len(meshes) == 9
        assert all(mesh.scheme == 'file' and mesh.path.endswith('.dae')
                   and Path(unquote(mesh.path)).is_file() for mesh in meshes)
        assert all(visual.find('material') is None for visual in visuals)
        if rviz:
            try:
                wait_for(lambda: 'opengl version' in log.read_text().lower()
                         and any(sub.node_name in {'rviz', 'rviz2'} for sub in
                                 client.get_subscriptions_info_by_topic(topic)), timeout=25)
            except AssertionError:
                pytest.fail(log.read_text())
            # Exercise the documented window close through RViz's File → Quit action.
            started = re.search(r'\[rviz2-\d+\]: process started with pid \[(\d+)\]', log.read_text())
            assert started, log.read_text()
            window = rviz_window(started[1])
            cli(['xdotool', 'windowfocus', '--sync', window, 'key', 'ctrl+q'])
            try:
                wait_for(lambda: re.search(r'\[rviz2-\d+\]: process has finished cleanly',
                                           log.read_text()), timeout=10)
            except AssertionError:
                pytest.fail(log.read_text())
            assert 'MILLY_TEST/finger_1' in cli(tf_command)
        assert process.poll() is None, log.read_text()
    assert process.returncode == 0, log.read_text()
    assert not re.search(r'process has died|could not load|error retrieving|unable to load|'
                         r'failed to (?:load|create .*render)|\[error\].*rviz',
                         log.read_text(), flags=re.IGNORECASE), log.read_text()
