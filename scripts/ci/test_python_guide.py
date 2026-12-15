"""Run the published Python SDK guide against the wheel-installed APIs and fake I/O."""
from pathlib import Path
import os
import re
import runpy
import shutil
import subprocess
import sys
import sysconfig
import time
from types import SimpleNamespace

import pytest

import motomind_milly as mm
from motomind_milly import profile
from motomind_robot_model import RobotModel

from test_readme_examples import COMMANDS, PRODUCT, fake_arm_io, load_example, queue_feedback
from documented_cli import example_commands, utf8_env


ROOT = Path(__file__).resolve().parents[2]
TEACHING_SAMPLE = Path('examples/python/configs/teleoperation_tool_setting_example.json')


def python_snippets(text):
    return re.findall(r'^```python\n(.*?)^```$', text, re.M | re.S)


@pytest.fixture(scope='module')
def guide():
    path = ROOT / 'docs/SDK_python_guide.md'
    if not path.is_file():
        path = ROOT / 'SDK_python_guide.md'  # source checkout before export
    text = path.read_text(encoding='utf-8')
    sections = re.findall(r'^## (\d+)\.[^\n]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    blocks = {int(number): python_snippets(body) for number, body in sections}
    blocks = {number: python for number, python in blocks.items() if python}
    assert sum(map(len, blocks.values())) == len(re.findall(r'^```python$', text, re.M))
    assert {number: len(python) for number, python in blocks.items()} == {
        1: 1, 2: 1, 3: 1, 4: 3, 5: 1, 6: 1, 8: 1, 9: 1,
    }, 'Update the guide tests when Python examples change'

    def run(section, namespace, *, snippet=0):
        code = blocks[section][snippet].replace('MILLY_ABCD', PRODUCT)
        exec(compile(code, f'{path} (section {section}, example {snippet + 1})', 'exec'), namespace)

    return blocks, run


@pytest.fixture
def teaching_sample(tmp_path, monkeypatch):
    base = ROOT
    if not (base / TEACHING_SAMPLE).is_file():
        source = ROOT.parents[2] / 'configs/teaching_devices' / TEACHING_SAMPLE.name
        base = tmp_path
        (base / TEACHING_SAMPLE).parent.mkdir(parents=True)
        shutil.copy2(source, base / TEACHING_SAMPLE)
    monkeypatch.chdir(base)
    return base / TEACHING_SAMPLE


def wait_for(predicate):
    deadline = time.monotonic() + 4
    while not predicate():
        assert time.monotonic() < deadline, 'the fake motor manager did not reach the expected state'
        time.sleep(0.01)


def test_saved_move_zero_program(guide, fake_arm_io, monkeypatch, tmp_path, capsys):
    blocks, _ = guide
    command = example_commands(ROOT, sys.platform, guide=True)['move_zero']
    example = tmp_path / command[1]
    example.write_text(blocks[1][0].replace('MILLY_ABCD', PRODUCT), encoding='utf-8')
    prompts = []

    def confirm(prompt):
        prompts.append(prompt)
        return ''

    monkeypatch.setattr('builtins.input', confirm)
    result = runpy.run_path(str(example), run_name='__main__')
    assert len(prompts) == 3
    assert result['duration'] > 0
    assert result['arm'].state() == mm.MotorManagerState.Shutdown
    assert '종료 실패' not in capsys.readouterr().out


def test_readback_motion_gravity_gripper_and_logging(guide, fake_arm_io, capsys):
    _, run = guide
    arm = mm.create_arm(PRODUCT)
    namespace = {'arm': arm, 'mm': mm}
    try:
        arm.set_robot_model(RobotModel(mm.milly_urdf()))
        assert arm.enable().ok
        wait_for(lambda: arm.state() == mm.MotorManagerState.Running)
        run(2, namespace)
        joints = arm.get_joint_angles()
        assert len(joints) == 7 and all(state.feedback_age_s >= 0 for state in arm.states())
        assert arm.get_flange_pose() == pytest.approx(arm.fk(joints[:6]))
        assert 'MotorManagerState.Running' in capsys.readouterr().out

        run(3, namespace)
        assert len(namespace['pose']) == 6
        with pytest.raises(ValueError, match='outside the allowed range'):
            arm.move_j([100.0] * 6)
        with pytest.raises(RuntimeError, match='IK did not converge'):
            arm.move_p([100.0, 100.0, 100.0, 0.0, 0.0, 0.0])

        run(4, namespace)
        run(4, namespace, snippet=1)
        wait_for(lambda: any(c.id == 3 and c.position == pytest.approx(-0.2)
                            for c in arm.manager.commands()))
        assert arm.is_ok()

        run(5, namespace)
        grip = namespace['grip']
        assert grip.range == (0.0, 2.11)
        assert grip.position == pytest.approx(arm.get_joint_angles()[6])
        assert grip.move(1.0, kp=8.0, kd=0.3) == 1.0
        wait_for(lambda: any(c.id == grip.motor_id and c.kp == pytest.approx(8.0)
                            and c.kd == pytest.approx(0.3) for c in arm.manager.commands()))

        run(6, namespace)
        wait_for(lambda: any(c.id == 1 and c.kp == 0.0 and c.kd == pytest.approx(0.3)
                            for c in arm.manager.commands()))
        arm.hold_mode()
        wait_for(lambda: any(c.id == 1 and c.kp > 0.0 for c in arm.manager.commands()))

        run(8, namespace)
        status = mm.logging_status()
        assert status['running'] and status['written'] > 0 and status['failures'] == 0
        assert repr(status['directory']) in capsys.readouterr().out

        run(4, namespace, snippet=2)  # published FLOAT → shutdown program
        assert arm.state() == mm.MotorManagerState.Shutdown
    finally:
        if arm.state() != mm.MotorManagerState.Shutdown:
            assert arm.shutdown().ok


def test_stop_disable_and_recover(fake_arm_io):
    arm = mm.create_arm(PRODUCT)
    rig = fake_arm_io[0][0]
    ids = range(1, 8)
    try:
        assert arm.state() == mm.MotorManagerState.Idle
        assert arm.enable().ok
        wait_for(lambda: arm.state() == mm.MotorManagerState.Running)
        result = arm.electronic_emergency_stop()
        assert result.ok and result.message
        assert arm.state() == mm.MotorManagerState.Fault and not arm.is_ok()
        assert 'electronic_emergency_stop' in arm.manager.fault_reason()
        assert arm.recover().ok
        assert arm.state() == mm.MotorManagerState.Idle
        # Begin a new ordered set of responses for the re-enable handshake.
        rig.fake.clear()
        queue_feedback(rig, ids, repetitions=1500)
        assert arm.enable().ok
        wait_for(lambda: arm.state() == mm.MotorManagerState.Running)
        # Disable also accepts Enabled. Stop periodic fake feedback before
        # queuing the STOP replies expected from each required motor.
        assert arm.stop_control_loop().ok
        rig.fake.clear()
        queue_feedback(rig, ids, mode_status=0)
        assert arm.disable().ok
        assert arm.state() == mm.MotorManagerState.Idle
    finally:
        assert arm.shutdown().ok
    assert not arm.enable().ok and not arm.disable().ok


def test_teaching_read_only_snippet(guide, teaching_sample, monkeypatch, capsys):
    from motomind_teaching import device
    from motomind_teaching.testing import FakeTransport

    _, run = guide
    ids = range(40, 47)
    transport = FakeTransport(ids, model={mid: 1190 if mid == 46 else 1200 for mid in ids})
    monkeypatch.setattr(device, 'DxlTransport', lambda port, baudrate: transport)
    run(9, {})
    assert capsys.readouterr().out.strip() == str((0.0,) * 7)
    assert transport.read_count == 2 and not transport.opened and not transport.writes


def test_published_teleop_gains_pass_the_example_limits(teaching_sample, monkeypatch):
    from motomind_teaching._profiles import load_profile

    path = ROOT / 'docs/python_examples.md'
    [gains] = python_snippets(path.read_text(encoding='utf-8'))
    namespace = {}
    exec(compile(gains, str(path), 'exec'), namespace)
    teleop = load_example('milly_teleop', monkeypatch)
    monkeypatch.setattr(teleop, 'KP', namespace['KP'])
    monkeypatch.setattr(teleop, 'KD', namespace['KD'])
    config, _ = profile.load_robot_profile(PRODUCT)
    motors = teleop.validate_follower(SimpleNamespace(_config=config), load_profile(teaching_sample))
    assert len(motors) == 7


def test_documented_serial_port_list(monkeypatch, capsys):
    from serial.tools import list_ports
    from serial.tools.list_ports_common import ListPortInfo

    device = ListPortInfo('COM4' if sys.platform == 'win32' else '/dev/ttyACM0')
    device.description = 'Fake teaching USB'
    device.hwid = 'USB VID:PID=1A86:7523'
    monkeypatch.setattr(list_ports, 'comports', lambda **_: [device])
    monkeypatch.setattr(sys, 'argv', list(COMMANDS['ports'][2:]))
    list_ports.main()
    result = capsys.readouterr()
    assert device.device in result.out and device.hwid in result.out
    assert '1 ports found' in result.err


@pytest.mark.parametrize('name', ['motomind-milly-robots', 'motomind-milly-gui'])
def test_installed_cli_entry_point_help(name):
    scripts = sysconfig.get_path('scripts')
    if sys.prefix == sys.base_prefix:
        scripts = sysconfig.get_path('scripts', scheme=sysconfig.get_preferred_scheme('user'))
    command = shutil.which(name, path=scripts)
    assert command, f'wheel did not install the {name} entry point'
    result = subprocess.run([command, '--help'], capture_output=True, env=utf8_env(os.environ),
                            encoding='utf-8', timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert '--help' in result.stdout
