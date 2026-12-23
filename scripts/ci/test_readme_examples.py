"""Run the exported Python examples with fake I/O and the wheel-installed SDK."""
from collections import deque
import importlib.util
import os
import socket
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

import motomind_milly as mm
from motomind_milly import _core, _sdk, identity
from documented_cli import ROOT, check_launcher, example_commands, utf8_env


EXAMPLES = ROOT / 'examples/python'
COMMANDS = example_commands(ROOT, sys.platform)
PRODUCT = 'MILLY_CITEST'
INTERFACE = 'can0'
PRODUCT_BYTES = PRODUCT.encode().ljust(16, b'\0')
PRODUCT_PAGES = (PRODUCT_BYTES[:8], PRODUCT_BYTES[8:])
BOARD_REPLIES = {
    identity.build_feedback_request(): (identity.feedback_id(), bytes(8)),
    **{identity.build_info_request(page): (identity.info_response_id(page), data)
       for page, data in zip((5, 6), PRODUCT_PAGES)},
}


class FakeCanSocket:
    """SocketCAN framing up to the point a real socket would send a frame."""
    frame = struct.Struct('=IB3x8s')

    def bind(self, address):
        assert address == (INTERFACE,)

    def send(self, frame):
        request, length, data = self.frame.unpack(frame)
        assert request & socket.CAN_EFF_FLAG
        reply = BOARD_REPLIES[(request & socket.CAN_EFF_MASK, data[:length])]
        if reply is None:
            self.response = None
            return
        response, payload = reply
        self.response = self.frame.pack(response | socket.CAN_EFF_FLAG, len(payload), payload)

    def settimeout(self, seconds):
        assert seconds > 0

    def recv(self, size):
        assert size == self.frame.size
        if self.response is None:
            raise socket.timeout()
        return self.response

    def close(self):
        pass


class FakeUsbDevice:
    """A dual-channel candleLight adapter at the PyUSB I/O boundary."""
    bus, address = 1, 2
    bEndpointAddress = 0x81
    frame = struct.Struct('<II4B8s')

    def __init__(self):
        self.claimed = False
        self.started = set()
        self.pending = deque()
        self.requests = []

    def is_kernel_driver_active(self, interface):
        assert interface == 0
        return False

    def set_configuration(self):
        assert not self.claimed
        self.claimed = True

    def get_active_configuration(self):
        out = SimpleNamespace(bEndpointAddress=0x02, write=self.write)
        return {(0, 0): SimpleNamespace(endpoints=lambda: (self, out))}

    def ctrl_transfer(self, direction, request, channel, index, payload):
        assert self.claimed and index == 0
        if direction == 0xC1:
            if request == 5:  # device config: two channels
                assert payload == 12
                return b'\0\0\0\1' + bytes(8)
            assert request == 4 and payload == 40  # bit timing constants
            return struct.pack('<10I', 0, 48_000_000, 1, 16, 1, 8, 4, 1, 1024, 1)
        assert direction == 0x41
        if request == 0:  # host byte order
            assert payload == struct.pack('<I', 0xBEEF)
        elif request == 1:  # 1 Mbps at a 48 MHz CAN clock
            prop, phase1, phase2, _, brp = struct.unpack('<5I', payload)
            assert (1 + prop + phase1 + phase2) * brp == 48
        else:
            assert request == 2  # channel start/reset
            mode, flags = struct.unpack('<2I', payload)
            assert mode in (0, 1) and flags == 0
            if mode == 1:
                self.started.add(channel)
            else:
                self.started.discard(channel)
        return len(payload)

    def write(self, raw, timeout=None):
        if timeout is not None:
            assert 0 < timeout <= 100
        echo, request, length, channel, flags, reserved, data = self.frame.unpack(raw)
        assert echo == flags == reserved == 0 and channel in self.started
        assert request & 0x80000000
        key = (request & 0x1FFFFFFF, data[:length])
        self.requests.append((channel, key))
        self.pending.append(raw)  # exercise transport filtering of a transmit echo
        reply = BOARD_REPLIES[key]
        if reply is None:
            self.pending.append(None)
            return
        response, payload = reply
        self.pending.append(self.frame.pack(0xFFFFFFFF, response | 0x80000000,
                                            len(payload), channel, 0, 0, payload))

    def read(self, size, timeout):
        assert size == 64 and timeout > 0
        frame = self.pending.popleft()
        if frame is None:
            import usb.core
            raise usb.core.USBTimeoutError('simulated missing board response')
        return frame

    def dispose(self):
        assert not self.started
        self.claimed = False


def queue_feedback(rig, motor_ids, *, repetitions=1, mode_status=2):
    motor_ids = tuple(motor_ids)
    for _ in range(repetitions):
        for motor_id in motor_ids:
            rig.push_feedback_on_send(motor_id, mode_status=mode_status)


@pytest.fixture
def fake_arm_io(monkeypatch, tmp_path):
    """Keep production discovery, create_arm, command streaming and shutdown."""
    monkeypatch.setenv('MOTOMIND_CONFIG_DIR', str(tmp_path))
    rigs = []

    def fake_manager(config):
        assert config.buses[0].config.interface_name == INTERFACE
        rig = _core.build_fake_rig(config.motors, config.buses[0].config)
        # Cover consecutive SDK guide motions and leave time for model startup.
        queue_feedback(rig, (motor.id for motor in config.motors), repetitions=1500)
        rigs.append(rig)
        return rig.manager

    dev = None
    if sys.platform.startswith('linux'):
        implementation = getattr(identity, '_implementation', identity)
        can_type = tmp_path / INTERFACE / 'type'
        can_type.parent.mkdir()
        can_type.write_text('280\n', encoding='ascii')
        (can_type.parent / 'flags').write_text('0x81\n', encoding='ascii')
        monkeypatch.setattr(implementation, 'Path', lambda _: tmp_path)
        monkeypatch.setattr(implementation, 'can_state', lambda _: None)
        monkeypatch.setattr(implementation, 'socket', SimpleNamespace(
            AF_CAN=socket.AF_CAN, SOCK_RAW=socket.SOCK_RAW, CAN_RAW=socket.CAN_RAW,
            CAN_EFF_FLAG=socket.CAN_EFF_FLAG, CAN_EFF_MASK=socket.CAN_EFF_MASK,
            timeout=socket.timeout, socket=lambda *_: FakeCanSocket()))
        monkeypatch.setattr(_sdk, 'make_motor_manager', fake_manager)
    else:
        import usb.core
        import usb.util

        dev = FakeUsbDevice()

        def fake_find(**options):
            assert options == {'find_all': True, 'idVendor': 0x1D50, 'idProduct': 0x606F}
            return [dev]

        def fake_native_manager(config, module, channel, pages):
            assert (module, channel) == (0, 0)
            assert not dev.claimed  # PyUSB was released before native open.
            assert len(pages) == 2
            identifier = PRODUCT.encode() + b'\0'
            for (request, response_id, expected), page, data in zip(
                    pages, (5, 6), (identifier[:8], identifier[8:])):
                assert (request.id, bytes(request.data)) == identity.build_info_request(page)
                assert response_id == identity.info_response_id(page)
                assert bytes(expected) == data
            return fake_manager(config)

        monkeypatch.setattr(usb.core, 'find', fake_find)
        monkeypatch.setattr(usb.util, 'dispose_resources', lambda device: device.dispose())
        monkeypatch.setattr(_core, '_build_verified_gsusb_manager', fake_native_manager)
    yield rigs, dev
    for rig in rigs:
        assert not rig.manager.control_loop_running()
        assert not rig.manager.fault_reason()
        assert rig.fake.take_sent_frame() is not None, 'example sent no native CAN frames'
    if dev is not None:
        assert not dev.claimed and not dev.pending


def documented_args(name):
    # Substitute only the values the guide asks the customer to supply.
    values = {'MILLY_ABCD': PRODUCT, 'PORT': 'COM4' if sys.platform == 'win32' else '/dev/ttyACM0'}
    return [values.get(arg, arg) for arg in COMMANDS[name][2:]]


def load_example(name, monkeypatch, *args):
    path = EXAMPLES / f'{name}.py'
    monkeypatch.syspath_prepend(str(EXAMPLES))
    monkeypatch.setattr(sys, 'argv', [str(path), *args])
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def test_discover_robots(fake_arm_io, monkeypatch, capsys):
    assert load_example('discover_robots', monkeypatch, *documented_args('discover_robots')).main() == 0
    output = capsys.readouterr().out
    assert f'{PRODUCT}  on {INTERFACE}' in output
    assert 'Communication check: PASS (10/10)' in output
    assert 'Response time: min=' in output and 'avg=' in output and 'max=' in output
    assert not fake_arm_io[0]
    if fake_arm_io[1] is not None:
        assert fake_arm_io[1].requests == [(0, key) for key in BOARD_REPLIES] * 10


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='SocketCAN')
def test_discover_robots_all_linux_links(fake_arm_io, tmp_path, monkeypatch, capsys):
    impl = getattr(identity, '_implementation', identity)
    for name in ('can1', 'can5', 'can17', 'wrist-can', 'eth0'):
        link = tmp_path / name
        link.mkdir()
        (link/'type').write_text('1' if name == 'eth0' else '280')
        (link/'flags').write_text('0x81')
    (tmp_path/'can0'/'flags').write_text('0x80')
    monkeypatch.setattr(impl, 'can_state', lambda name: 'BUS-OFF' if name == 'can5' else None)
    calls = []

    def read(name, request, response_id, deadline):
        calls.append(name)
        if name != 'can1':
            return BOARD_REPLIES[request][1]

    monkeypatch.setattr(impl, '_timed_read', read)
    assert load_example('discover_robots', monkeypatch).main() == 0
    output = capsys.readouterr().out
    assert 'can0: skipped (DOWN)' in output and 'can5: skipped (BUS-OFF)' in output
    assert calls == ['can1'] + ['can17']*30 + ['wrist-can']*30
    assert output.count('PASS (10/10)') == 2 and 'on wrist-can' in output
    calls.clear()
    assert load_example('discover_robots', monkeypatch, '--interface', 'can1').main() == 1
    assert calls == ['can1']
    assert not fake_arm_io[0]


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='SocketCAN')
def test_discover_robots_no_active_links(fake_arm_io, tmp_path, monkeypatch, capsys):
    (tmp_path/'can0'/'flags').write_text('0x80')
    assert load_example('discover_robots', monkeypatch).main() == 1
    assert 'no robots found' in capsys.readouterr().out


@pytest.mark.parametrize('missing, message, arm_error', [
    ('feedback', 'Board feedback timeout: 1', 'no ID board feedback'),
    (5, 'Product ID page 5 timeout: 10', 'no response to product ID page 5 after 3 attempts'),
    (6, 'Product ID page 6 timeout: 10', 'no response to product ID page 6 after 3 attempts'),
    ('blank', 'no product ID programmed', 'no product ID programmed'),
])
def test_discover_robots_unverified_id(fake_arm_io, monkeypatch, capsys, caplog, missing, message, arm_error):
    """A missing frame must never look like an unprogrammed board or a successful lookup."""
    feedback, page5, page6 = BOARD_REPLIES
    if missing == 'blank':
        for key in (page5, page6):
            monkeypatch.setitem(BOARD_REPLIES, key, (BOARD_REPLIES[key][0], bytes(8)))
    else:
        key = {'feedback': feedback, 5: page5, 6: page6}[missing]
        monkeypatch.setitem(BOARD_REPLIES, key, None)
    example = load_example('discover_robots', monkeypatch, *documented_args('discover_robots'))
    assert example.main() == 1
    # The SDK's stderr writer can still be draining a previous create_arm error.
    # Inspect the CLI result and this test's log records at their source.
    stdout = capsys.readouterr().out
    assert INTERFACE in stdout and message in stdout
    assert 'Communication check: FAIL (0/10)' in stdout
    assert ('Checks skipped: 9' in stdout) == (missing == 'feedback')
    assert PRODUCT not in stdout and PRODUCT not in caplog.text
    assert ('no product ID programmed' in stdout) == (missing == 'blank')
    if fake_arm_io[1] is not None:
        expected = {'feedback': [feedback], 5: [feedback, page5] * 10,
                    6: [feedback, page5, page6] * 10, 'blank': [feedback, page5, page6] * 10}
        assert fake_arm_io[1].requests == [(0, key) for key in expected[missing]]
    with pytest.raises(RuntimeError, match=arm_error):
        mm.create_arm(PRODUCT)
    assert not fake_arm_io[0]


@pytest.mark.parametrize('fault,reason', [
    ('drop', 'Product ID page 6 timeout: 1'),
    ('change', 'Product ID mismatch'),
])
def test_discover_robots_intermittent_failure(fake_arm_io, monkeypatch, capsys, fault, reason):
    # Exercise the real transport and CLI. Only the fourth page 6 reply differs.
    class Replies(dict):
        reads = 0

        def __getitem__(self, key):
            reply = super().__getitem__(key)
            if key == identity.build_info_request(6):
                self.reads += 1
                if self.reads == 4:
                    return None if fault == 'drop' else (reply[0], b'OTHER\0\0\0')
            return reply

    replies = Replies(BOARD_REPLIES)
    monkeypatch.setattr(sys.modules[__name__], 'BOARD_REPLIES', replies)
    example = load_example('discover_robots', monkeypatch, *documented_args('discover_robots'))
    assert example.main() == 1
    output = capsys.readouterr().out
    assert 'Communication check: FAIL (9/10)' in output and reason in output
    assert replies.reads == 10
    assert not fake_arm_io[0]


def test_wrong_product_id_never_opens_motor_transport(fake_arm_io):
    with pytest.raises(RuntimeError, match='no connected robot'):
        mm.create_arm('MILLY_WRONG')
    assert not fake_arm_io[0]
    if fake_arm_io[1] is not None:
        assert fake_arm_io[1].requests == [(channel, key) for channel in (0, 1)
                                           for key in BOARD_REPLIES]


def test_motor_state_check(fake_arm_io, monkeypatch, capsys):
    example = load_example('motor_state_check', monkeypatch, *documented_args('motor_state_check'))
    assert example.main() == 0
    output = capsys.readouterr().out
    assert '[7] pos=' in output and '[done] disconnected' in output
    assert len(fake_arm_io[0]) == 1


def test_motor_state_check_reads_only_the_chosen_motors(fake_arm_io, monkeypatch, capsys):
    example = load_example('motor_state_check', monkeypatch, *documented_args('motor_state_check'),
                           '--motor-ids', '1', '3')
    assert example.main() == 0
    output = capsys.readouterr().out
    assert '[1] pos=' in output and '[3] pos=' in output and '[2] pos=' not in output


@pytest.mark.parametrize('name', ['move_j_test', 'move_p_test'])
def test_max_vel_option_sets_the_motion_speed(fake_arm_io, monkeypatch, capfd, name):
    run_motion_example(fake_arm_io, monkeypatch, name, 0.2, '--product-id', PRODUCT, '--gui=false', '--max-vel', '0.4')
    assert '(peak 0.40 rad/s)' in capfd.readouterr().err


@pytest.mark.parametrize(('name', 'message', 'wait', 'extra_args'), [
    ('move_j_test', 'zero posture reached', 0.2, ()),
    ('move_p_test', 'zero posture reached', 0.2, ()),
    ('move_mit_test', 'zero posture reached', 0.2, ()),
    ('move_mit_test', 'zero posture reached', 0.2, ('--gravity-compensation',)),
    ('gravity_float', 'FLOAT (gravity comp ON)', 0.1, ()),
])
def test_headless_motion_example(fake_arm_io, monkeypatch, capsys, name, message, wait, extra_args):
    run_motion_example(fake_arm_io, monkeypatch, name, wait, *documented_args(name), *extra_args)
    output = capsys.readouterr().out
    assert message in output and '[stop] SDK shutdown completed' in output


def run_motion_example(fake_arm_io, monkeypatch, name, wait, *args):
    """Stop the example with Ctrl+C once all seven motors receive its commands."""
    example = load_example(name, monkeypatch, *args)
    monkeypatch.setattr('builtins.input', lambda _: '')

    def stop_after_command(seconds):
        if seconds != wait:
            return time.sleep(seconds)
        manager = fake_arm_io[0][0].manager
        assert manager.state() == mm.MotorManagerState.Running
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            commands = {cmd.id: cmd for cmd in manager.commands()}
            if len(commands) == 7 and (name != 'gravity_float' or (
                    commands[2].kp == 0 and commands[2].kd == pytest.approx(0.3))):
                raise KeyboardInterrupt
            time.sleep(.01)
        pytest.fail(f'{name}: expected seven motor commands with the example gains')

    monkeypatch.setattr(example, 'time', SimpleNamespace(sleep=stop_after_command,
                                                        monotonic=time.monotonic))
    if name == 'move_mit_test':
        monkeypatch.setattr(example, 'WARMUP_SECONDS', 0.15)
    assert example.main() == 0


def test_gripper(fake_arm_io, monkeypatch, capsys):
    example = load_example('gripper_test', monkeypatch, *documented_args('gripper_test'), '--joint', 'gripper')
    keys = iter(('o', 's', 'c', 's', 'k', '8 0.3', '1.2', 's', 'q'))
    monkeypatch.setattr('builtins.input', lambda _: next(keys, 'q'))
    assert example.main() == 0
    output = capsys.readouterr().out
    for target in ('+2.110', '+0.000', '+1.200'):
        assert f'target={target} rad' in output
    assert 'gains -> kp=8.0 kd=0.3' in output
    assert 'SDK shutdown completed' in output
    assert len(fake_arm_io[0]) == 1


def test_dxl_only():
    python = check_launcher(os.environ)
    output = subprocess.run([python, COMMANDS['dxl_only'][1], *documented_args('dxl_only'),
                             '--fake', '--auto-start', '--duration', '0.1'], cwd=ROOT,
                            env=utf8_env(os.environ), encoding='utf-8', capture_output=True, timeout=30)
    assert output.returncode == 0, output.stdout + output.stderr
    assert 'FAKE:' in output.stdout and 'DXL torque OFF; port closed.' in output.stdout
    angles, torque = output.stdout.index('joint_1     +0.000'), output.stdout.index('Enter to enable DXL torque')
    assert angles < torque


def test_motion_monitor_closes_on_interrupt_before_move(fake_arm_io, monkeypatch, capsys):
    from motomind_milly import _position_gui_process

    calls = []

    class Monitor:
        def __init__(self, manager, config, *, poll_ms, title, feedback_snapshot):
            assert poll_ms == 100 and PRODUCT in title and len(config.motors) == 7
            self.manager = manager
            self.feedback_snapshot = feedback_snapshot

        def start(self, *, wait):
            assert wait and not self.manager.control_loop_running()
            assert self.feedback_snapshot() == {}
            calls.append('start')

        def close(self, *, wait):
            assert wait and not self.manager.control_loop_running()
            calls.append('close')

    def interrupt(_):
        assert fake_arm_io[0][0].manager.control_loop_running()
        raise KeyboardInterrupt

    monkeypatch.setattr(_position_gui_process, 'PositionProcessMonitor', Monitor)
    monkeypatch.setattr('builtins.input', interrupt)
    example = load_example('move_j_test', monkeypatch, '--product-id', PRODUCT, '--gui=true')
    assert example.main() == 0
    assert calls == ['start', 'close']
    output = capsys.readouterr().out
    assert '[stop] SDK shutdown completed' in output and 'zero posture reached' not in output


needs_screen = pytest.mark.skipif(
    sys.platform.startswith('linux') and not os.environ.get('DISPLAY'), reason='needs a display')


@needs_screen
@pytest.mark.parametrize('name', [path.stem for path in sorted(EXAMPLES.glob('*.py'))
                                  if "'--gui'" in path.read_text(encoding='utf-8').replace('"', "'")])
def test_example_opens_its_window_by_default(fake_arm_io, monkeypatch, capsys, name):
    """Without --gui=false a customer gets the real window, not a stand-in."""
    pytest.importorskip('tkinter')
    from motomind_milly._position_gui_process import PositionProcessMonitor

    windows, start = [], PositionProcessMonitor.start

    def record(self, *, wait):
        start(self, wait=wait)  # returns only after Tk has drawn the window
        assert self._worker.process.poll() is None
        windows.append(self)

    monkeypatch.setattr(PositionProcessMonitor, 'start', record)
    wait = 0.1 if name == 'gravity_float' else 0.2
    run_motion_example(fake_arm_io, monkeypatch, name, wait, '--product-id', PRODUCT)
    assert '[stop] SDK shutdown completed' in capsys.readouterr().out
    assert len(windows) == 1 and windows[0]._worker.process.poll() is not None


@needs_screen
def test_camera_preview_shows_real_opencv_window(monkeypatch, tmp_path, capsys):
    """Only the camera is replaced, by a recorded video."""
    cv2 = pytest.importorskip('cv2')
    import numpy as np

    video = tmp_path/'camera.avi'
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'MJPG'), 30, (64, 48))
    for shade in range(2000):
        writer.write(np.full((48, 64, 3), shade % 256, np.uint8))
    writer.release()
    camera = load_example('camera_preview', monkeypatch)
    options = SimpleNamespace(width=64, height=48, fps=30, duration=0.5)
    camera.show_preview(cv2, str(video), cv2.CAP_ANY, 'recorded', options)
    assert '64x48' in capsys.readouterr().out


@pytest.mark.parametrize('gravity_enabled', [False, True], ids=['gravity-off', 'gravity-on'])
def test_milly_teleop(fake_arm_io, monkeypatch, capsys, gravity_enabled):
    from motomind_milly._motion_gravity import MotionGravity

    prepare = MotionGravity._prepare
    initialization_states = []

    def slow_prepare(projection):
        if projection._model is None:
            initialization_states.append(projection._m.state())
            assert projection._m.state() == mm.MotorManagerState.Idle, (
                'cold gravity initialization must finish before enabling the arm')
            assert not projection._m.control_loop_running()
            time.sleep(0.15)
        return prepare(projection)

    monkeypatch.setattr(MotionGravity, '_prepare', slow_prepare)
    key = 'milly_teleop_gravity' if gravity_enabled else 'milly_teleop'
    args = [*documented_args(key), '--duration', '0.3']
    example = load_example('milly_teleop', monkeypatch, *args)
    setup = example.setup
    run_teleop = example.run_teleop

    def auto_confirm(*args, **kwargs):
        return run_teleop(*args, confirm=lambda *_: None, **kwargs)

    monkeypatch.setattr(example, 'setup', lambda args: setup(args, fake=True))
    monkeypatch.setattr(example, 'run_teleop', auto_confirm)
    monkeypatch.setattr(example, 'HOLD_SECONDS', 0.1)
    monkeypatch.setattr(example, 'WARMUP_SECONDS', 0.1)
    assert example.main() == 0
    output = capsys.readouterr().out
    assert 'Interpolating' in output and 'Milly shutdown completed.' in output
    assert output.index('teaching     Milly      diff') < output.index('Enter to start Milly')
    assert 'DXL torque OFF; port closed.' in output
    assert initialization_states == ([mm.MotorManagerState.Idle] if gravity_enabled else [])
    assert len(fake_arm_io[0]) == 1


def test_milly_teleop_blocks_teaching_angle_outside_safety(fake_arm_io, monkeypatch, capsys):
    """Clipping turns a joint one motor turn off into a valid limit command; the SDK must stop it."""
    example = load_example('milly_teleop', monkeypatch, *documented_args('milly_teleop'), '--duration', '0.1')
    setup, run_teleop = example.setup, example.run_teleop
    transports = []

    def one_turn_off(args):
        dev, controller, profile = setup(args, fake=True)
        dev._io.positions_raw[0] -= 4096
        transports.append(dev._io)
        return dev, controller, profile

    def confirm(*_):
        pytest.fail('teleop asked to start outside the safety range')

    monkeypatch.setattr(example, 'setup', one_turn_off)
    monkeypatch.setattr(example, 'run_teleop', lambda *a, **k: run_teleop(*a, confirm=confirm, **k))
    assert example.main() == 1
    output = capsys.readouterr().out
    assert 'ERROR: joint_1 reads -6.28 rad, outside the Milly safety range' in output
    assert 'Interpolating' not in output
    [rig] = fake_arm_io[0]
    assert rig.fake.take_sent_frame() is None  # Milly received no command at all
    fake_arm_io[0].clear()  # the fixture otherwise requires sent frames
    assert all(value == 0 for _, address, _, value in transports[0].writes if address == 64)


def test_camera_help_without_sdk_or_opencv():
    output = subprocess.run([sys.executable, '-S', str(EXAMPLES/'camera_preview.py'), '--help'],
                            env=utf8_env(os.environ), encoding='utf-8', capture_output=True, timeout=20)
    assert output.returncode == 0, output.stdout + output.stderr
    assert '--list' in output.stdout and '--device' in output.stdout
    assert '카메라' in output.stdout


@pytest.mark.parametrize('scenario', ['denied', 'missing', 'io_error', 'partial'])
def test_camera_linux_access(monkeypatch, tmp_path, capsys, scenario):
    """Run discovery against fake video nodes without opening a camera or changing permissions."""
    camera = load_example('camera_preview', monkeypatch)
    monkeypatch.setattr(camera, 'sys', SimpleNamespace(platform='linux', stderr=sys.stderr))
    sys_class, dev = tmp_path / 'sys', tmp_path / 'dev'
    sys_class.mkdir()
    dev.mkdir()
    if scenario != 'missing':
        for node in ('video0', 'video1'):
            (sys_class / node).mkdir()
            (dev / node).touch()

    def query(device):
        if scenario == 'partial' and device.name == 'video0':
            return 'USB Camera', 'usb-test'
        if scenario == 'io_error':
            raise OSError(5, 'Input/output error')
        # Detection must also work with a localized strerror.
        raise PermissionError(13, 'Permission denied' if device.name == 'video0' else '접근 거부')

    discover = camera.discover_cameras
    monkeypatch.setattr(camera, 'discover_cameras', lambda: discover(sys_class, dev))
    monkeypatch.setattr(camera, 'query_capture', query)
    monkeypatch.setattr(camera, 'preview', lambda *_: pytest.fail('unexpected video stream'))
    for argv in (['--list'], documented_args('camera_preview')):
        if scenario == 'partial' and not argv:
            argv = ['--device', str(dev / 'video1')]
        assert camera.main(argv) == (0 if scenario == 'partial' and argv == ['--list'] else 1)
        out, err = capsys.readouterr()
        assert ('USB Camera' in out) == (scenario == 'partial')
        assert ('영상 입력 장치가 없습니다' in out + err) == (scenario == 'missing')
        if scenario in ('denied', 'partial'):
            assert err.count('sudo usermod -aG video "$USER"') == 1
            assert '로그아웃' in err and 'SSH' in err and 'camera_preview.py --list' in err
            assert 'video1' in err and '접근 거부' in err
            if scenario == 'denied':
                assert 'video0' in err and 'Permission denied' in err
        else:
            assert 'usermod' not in err
            if scenario == 'io_error':
                assert 'Input/output error' in err


@pytest.mark.parametrize('system', ['linux', 'win32', pytest.param(
    'darwin', marks=pytest.mark.skipif(tuple(map(int, mm.__version__.split('.')[:2])) < (1, 3),
                                      reason='macOS camera support starts in 1.3'))])
def test_camera_preview_with_fake_capture(monkeypatch, tmp_path, system):
    camera = load_example('camera_preview', monkeypatch)
    monkeypatch.setattr(camera, 'sys', SimpleNamespace(platform=system, executable=sys.executable,
                                                       stderr=sys.stderr))
    events, requested = [], {}

    def open_capture(source, backend):
        events.append(('open', source, backend))
        return True

    capture = SimpleNamespace(
        open=open_capture,
        set=lambda key, value: requested.update({key: value}) or True, get=lambda *_: 30,
        read=lambda: (True, SimpleNamespace(shape=(720, 1280, 3))),
        release=lambda: events.append(('release',)),
    )
    cv2 = SimpleNamespace(
        CAP_V4L2=200, CAP_MSMF=1400, CAP_AVFOUNDATION=1200,
        CAP_PROP_FOURCC=6, CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4, CAP_PROP_FPS=5, CAP_PROP_BUFFERSIZE=38, WINDOW_NORMAL=0,
        error=type('OpenCvError', (Exception,), {}),
        getBuildInformation=lambda: 'GUI: test', VideoCapture=lambda: capture,
        VideoWriter_fourcc=lambda *_: 0, namedWindow=lambda *_: None, resizeWindow=lambda *_: None,
        imshow=lambda *_: events.append(('frame',)), waitKey=lambda *_: ord('q'),
        destroyAllWindows=lambda: events.append(('close-window',)),
    )
    monkeypatch.setitem(sys.modules, 'cv2', cv2)
    if system in {'win32', 'darwin'}:
        backend = cv2.CAP_MSMF if system == 'win32' else cv2.CAP_AVFOUNDATION
        device = SimpleNamespace(index=7, name='Fake camera', backend=backend)

        def enumerate_cameras(requested_backend):
            assert requested_backend == backend
            return [device]

        monkeypatch.setitem(sys.modules, 'cv2_enumerate_cameras', SimpleNamespace(
            enumerate_cameras=enumerate_cameras))
        source, selection = device.index, '1'
    else:
        path = tmp_path / 'video0'
        path.touch()
        by_path = None
        if sys.platform != 'win32':
            by_path = tmp_path / 'v4l/by-path/usb-test-video-index0'
            by_path.parent.mkdir(parents=True)
            by_path.symlink_to(path)
        device = camera.Camera(path, 'Fake camera', 'usb-test', by_path=by_path)
        monkeypatch.setattr(camera, 'discover_cameras', lambda: ([device], {}))
        monkeypatch.setenv('DISPLAY', ':fake')
        source = str(device.preferred_path)
        backend, selection = cv2.CAP_V4L2, source
    assert camera.main(['--list']) == 0
    assert not events
    monkeypatch.setattr('builtins.input', lambda _: '1')
    assert camera.main(documented_args('camera_preview')) == 0
    assert (requested[3], requested[4], requested[5]) == (1280, 720, 30)
    assert camera.main(['--device', selection, '--width', '640', '--height', '480', '--fps', '15']) == 0
    assert (requested[3], requested[4], requested[5]) == (640, 480, 15)
    expected = [('open', source, backend), ('frame',), ('release',), ('close-window',)]
    assert events == expected * 2


def test_virtual_robot_feedback():
    from motomind_milly import profile
    from virtual_feedback import check_motor_feedback

    config, _ = profile.load_robot_profile('MILLY_CI')
    rig = _core.build_fake_rig(config.motors)
    assert rig.manager.open()
    try:
        check_motor_feedback(rig.manager, rig.fake.push_receive_frame)
    finally:
        rig.manager.close()
