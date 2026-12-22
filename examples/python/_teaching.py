"""Shared teaching example setup; no Milly, ROS, or CAN imports."""
import argparse
from contextlib import contextmanager
import math
from pathlib import Path
import select
import signal
import sys
import time

from motomind_teaching import TeachingDevice
from motomind_teaching.feedback import TeachingFeedback
from motomind_teaching._profiles import load_profile
from motomind_teaching.serial_access import DEFAULT_PORT


POSE_DIFFERENCE_RAD = .5  # Mark a larger Milly/teaching difference in the start table.


def positive(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError('expected a finite positive value')
    return value


def parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--port', default=DEFAULT_PORT)
    nearby = Path(__file__).parent / 'configs/teleoperation_tool_setting_example.json'
    default_profile = nearby
    if not nearby.is_file():
        for ancestor in Path(__file__).resolve().parents:
            candidate = ancestor/'configs/teaching_devices/teleoperation_tool_setting_example.json'
            if candidate.is_file():
                default_profile = candidate
                break
    parser.add_argument('--profile', type=Path, default=default_profile)
    parser.add_argument('--rate-hz', type=positive, default=30.)
    parser.add_argument('--duration', type=positive, help='stop after N seconds; default: Ctrl+C')
    return parser


def setup(args, *, fake=False):
    if not 0 < args.rate_hz <= 100:
        raise ValueError('rate-hz must be in (0, 100]')
    profile = load_profile(args.profile)
    transport = None
    if fake:
        from motomind_teaching.device import MODELS
        from motomind_teaching.testing import FakeTransport
        numbers = {name: number for number, name in MODELS.items()}
        transport = FakeTransport(profile['ids'])
        transport.model = {mid: numbers[name] for mid, name in zip(profile['ids'], profile['models'])}
        print('FAKE: no serial device or robot is opened.')
    dev = TeachingDevice.from_profile(args.port, args.profile, transport=transport)
    controller = TeachingFeedback(dev, profile)
    gripper = profile['joint_names'].index('gripper')
    print(f"DXL gripper settings: P={controller.p_gain[gripper]}, "
          f"restoring target={profile['teleop_feedback']['gripper_target_rad']:g} rad, "
          f"output max={controller.policy.limits[gripper][1]:g} rad", flush=True)
    return dev, controller, profile


@contextmanager
def ignore_signals():
    previous = {s: signal.signal(s, signal.SIG_IGN) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


@contextmanager
def session(dev):
    previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    def interrupt(*_):
        raise KeyboardInterrupt()
    try:
        for sig in previous:
            signal.signal(sig, interrupt)
        dev.open()
        yield dev
    finally:
        try:
            with ignore_signals():
                dev.close()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def _windows_enter_pressed():
    import msvcrt

    if not msvcrt.kbhit():
        return False
    key = msvcrt.getwch()
    if key in ('\x00', '\xe0'):
        msvcrt.getwch()  # Consume the extended key's scan code.
        return False
    return key == '\r'


def print_angles(controller, milly=None):
    """List every teaching angle, and Milly's when given, for a check before the start."""
    angles = controller.device.read_unclipped_positions()
    outside = controller.policy.outside_safety(angles)
    print('Check the angles (rad) before you start:')
    print(f"  {'axis':<8}{'teaching':>10}" + (f"{'Milly':>10}{'diff':>10}" if milly is not None else ''))
    for i, (name, angle) in enumerate(zip(controller.joint_names, angles)):
        row, note = f'  {name:<8}{angle:>+10.3f}', ''
        if milly is not None and milly[i] is None:
            row += f"{'-':>10}{'-':>10}"
        elif milly is not None:
            row += f'{milly[i]:>+10.3f}{angle - milly[i]:>+10.3f}'
            if abs(angle - milly[i]) > POSE_DIFFERENCE_RAD:
                note = '  <-- different pose'
        if i in outside:
            note = '  <-- outside safety range'
        print(row + note)
    print('Each angle must match the real pose of the teaching device. If one looks wrong, press Ctrl+C.', flush=True)


def _live_angles(controller):
    angles = controller.device.read_unclipped_positions()
    outside = controller.policy.outside_safety(angles)
    return 'Now ' + ''.join(f"{f'J{i + 1}' if i < 6 else 'G'} {angle:+.2f}{'!' if i in outside else ' '}"
                            for i, angle in enumerate(angles))


def wait_for_enter(controller, step, rate_hz):
    """Call step() for fresh DXL reads/force updates while waiting; disconnect cancels start."""
    windows = sys.platform == 'win32'
    if windows and (sys.stdin is None or not sys.stdin.isatty()):
        raise RuntimeError('On Windows, run this example in an interactive terminal to press Enter.')

    live, next_line = sys.stdout.isatty(), -math.inf
    try:
        while True:
            start = time.monotonic()
            step()
            if live and start >= next_line:
                print('\r' + _live_angles(controller), end='', flush=True)
                next_line = start + .2
            if windows:
                if _windows_enter_pressed():
                    print(flush=True)
                    return
            elif select.select([sys.stdin], [], [], 0)[0]:
                if not sys.stdin.readline():
                    raise EOFError('input closed; start cancelled')
                return
            time.sleep(max(0., 1 / rate_hz - (time.monotonic() - start)))
    except BaseException:
        if live:
            print(flush=True)  # keep the next message off the live line
        raise
